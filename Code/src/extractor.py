"""
异步LLM术语提取引擎
使用LLM从专利摘要中提取技术术语，过滤专利套话
"""

import asyncio
import aiohttp
import json
import logging
from pathlib import Path
from typing import List, Dict, Optional, Sequence, Tuple

from .config import Config
from .utils import safe_json_parse, clean_term, filter_generic_terms

logger = logging.getLogger(__name__)


class LLMRequestError(RuntimeError):
    pass

class BatchExtractionFormatError(ValueError):
    pass

class AsyncTermExtractor:
    """异步术语提取器，使用LLM从专利摘要中提取技术术语 """

    def __init__(self, config: Config):
        self.config = config
        self.semaphore = asyncio.Semaphore(config.max_concurrent)
        self.session: Optional[aiohttp.ClientSession] = None
        self.stats = {
            "api_calls": 0,
            "fallback_splits": 0,
            "empty_recovery_calls": 0,
            "empty_recovered_patents": 0,
        }

    async def __aenter__(self):
        connector = aiohttp.TCPConnector(
            limit=max(self.config.max_concurrent * 2, 32),
            ttl_dns_cache=300,
            enable_cleanup_closed=True,
        )
        self.session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=self.config.api_timeout),
            connector=connector,
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

    def _create_extraction_prompt(self, patent_batch: Sequence[Dict[str, str]]) -> List[Dict[str, str]]:
        """构建批量提取提示词。"""
        system_prompt = """你是顶级中文专利术语抽取专家。请从专利摘要中提取“可验证、可归类、具有明确技术含义”的关键技术术语。

抽取目标：
1. 优先保留具体技术实体：设备/器件、材料、工艺、算法、模型、协议、标准、物理化学机制、专业信号或参数名。
2. 术语必须直接由摘要支持，不要脑补，不要扩写，不要引入摘要未出现的新概念。
3. 标题可用于判定摘要中的核心技术对象与规范叫法，但不得引入标题和摘要都未明确支持的新概念。
4. 术语应尽量规范化为领域常用叫法，保留必要缩写，如 FPGA、FRFT、IPv6、OLED。
5. 对机械、结构、装配、包装、家电、建材、服装、农机等专利，若标题或摘要中存在稳定的专用复合名词，也应提取，例如“电缆推送设备”“软硬包墙板结构”“乳房支撑服装”“燃气点燃系统”。
6. 每条专利返回 3-8 个术语；如果信息不足，可少于 3 个，但应先尽力抽取标题/摘要中最稳定、最具体的技术名词。

强制排除：
1. 专利套话：本发明、一种、实施例、有益效果、技术方案、权利要求等。
2. 过泛词：方法、系统、装置、设备、模块、单元、结构、步骤、过程、平台等，除非和领域修饰语共同构成稳定技术词。
3. 空泛形容词或动作：高效、优化、改进、提高、实现、提供、用于、具有等。
4. 纯业务词、用途词、效果词、行政词、市场词。

输出要求：
1. 只返回一个 JSON 对象，不要 markdown，不要解释。
2. JSON 结构必须为 {"results":[{"id":"P00001","terms":["术语1","术语2"]}]}。
3. 必须覆盖全部输入 id，且顺序与输入一致。
4. 每个 terms 内去重，按技术核心性和专属性从高到低排序。"""

        patents_payload = {
            "patents": [
                {
                    "id": item["id"],
                    "title": item.get("title", ""),
                    "abstract": item["abstract"],
                }
                for item in patent_batch
            ]
        }
        user_prompt = (
            "请处理以下专利摘要，并严格按指定 JSON 结构返回每条专利的术语结果：\n\n"
            f"{json.dumps(patents_payload, ensure_ascii=False)}"
        )

        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]

    def _create_recovery_prompt(self, patent: Dict[str, str]) -> List[Dict[str, str]]:
        """为批量空结果专利构建更强约束的单条恢复提示词"""
        system_prompt = """你是顶级中文专利术语抽取专家。下面给你一条此前批量抽取为空的专利，请进行高召回但仍保持专业性的二次抽取。

规则：
1. 优先抽取标题和摘要共同支持的稳定技术名词。
2. 对于机械结构、装配件、专用产品、控制对象、包装结构、服装器具、农业装备等，允许保留带修饰语的复合名词。
3. 可以抽取领域特定的“X装置”“X系统”“X结构”“X方法”，前提是它们不是泛词，而是被明确限定为专用技术对象。
4. 不要输出专利套话、功能效果词、纯动作词、泛化部件词。
5. 若确实只能识别到 1-2 个稳定技术词，也要返回，不要因为数量不足而置空。

只返回 JSON：
{"terms":["术语1","术语2"]}"""

        user_prompt = (
            "请从以下专利标题与摘要中提取技术术语。\n\n"
            f"标题：{patent.get('title', '').strip()}\n"
            f"摘要：{patent.get('abstract', '').strip()}\n\n"
            "仅返回 JSON。"
        )
        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

    async def _call_llm_api(
        self,
        messages: List[Dict[str, str]],
        max_tokens: int,
        retry_count: int = 0,
    ) -> str:
        """调用LLM API，带重试逻辑"""
        if not self.session:
            raise RuntimeError("Session未初始化")

        async with self.semaphore:
            try:
                self.stats["api_calls"] += 1
                payload = {
                    "model": self.config.model,
                    "messages": messages,
                    "temperature": 0.1,
                    "max_tokens": max_tokens
                }

                headers = {
                    "Authorization": f"Bearer {self.config.api_key}",
                    "Content-Type": "application/json"
                }

                async with self.session.post(
                    f"{self.config.api_base_url}/chat/completions",
                    json=payload,
                    headers=headers
                ) as response:
                    if response.status == 200:
                        data = await response.json()
                        return data['choices'][0]['message']['content']
                    else:
                        error_text = await response.text()
                        raise Exception(f"API错误 {response.status}: {error_text}")

            except Exception as e:
                if retry_count < self.config.max_retries:
                    wait_time = 2 ** retry_count
                    # 网络错误时增加等待时间
                    if "WinError" in str(e) or "Connection" in str(e):
                        wait_time = wait_time * 2  # 双倍等待时间
                    logger.warning(f"API调用失败，{wait_time}秒后重试: {e}")
                    await asyncio.sleep(wait_time)
                    return await self._call_llm_api(messages, max_tokens, retry_count + 1)
                else:
                    logger.error(f"API调用失败，已达最大重试次数: {e}")
                    raise LLMRequestError(str(e)) from e

    def _postprocess_terms(self, terms: Sequence[str]) -> List[str]:
        cleaned_terms = [clean_term(term, self.config.min_term_length) for term in terms]
        cleaned_terms = [t for t in cleaned_terms if t]
        filtered_terms = filter_generic_terms(cleaned_terms)
        deduped_terms = list(dict.fromkeys(filtered_terms))
        return deduped_terms[:self.config.max_terms_per_patent]

    def _resolve_patent_id(self, raw_id, expected_ids: Sequence[str]) -> Optional[str]:
        patent_id = str(raw_id).strip()
        if not patent_id:
            return None
        if patent_id in expected_ids:
            return patent_id
        if patent_id.isdigit():
            idx = int(patent_id)
            if 0 <= idx < len(expected_ids):
                return expected_ids[idx]
            if 1 <= idx <= len(expected_ids):
                return expected_ids[idx - 1]
        return None

    def _parse_batch_response(
        self,
        response: str,
        expected_ids: Sequence[str],
    ) -> Tuple[Dict[str, List[str]], set[str]]:
        """解析批量提取结果，返回术语映射和成功覆盖的专利 id。"""
        data = safe_json_parse(response)
        raw_results = (
            data.get("results")
            or data.get("patents")
            or data.get("items")
            or data.get("data")
            or []
        )
        if not isinstance(raw_results, list):
            raise BatchExtractionFormatError("批量响应中 results 不是列表")

        parsed_map: Dict[str, List[str]] = {patent_id: [] for patent_id in expected_ids}
        covered_ids: set[str] = set()

        for item in raw_results:
            if not isinstance(item, dict):
                continue

            patent_id = self._resolve_patent_id(
                item.get("id", item.get("patent_id", item.get("index"))),
                expected_ids,
            )
            if patent_id is None:
                continue

            raw_terms = item.get("terms", item.get("keywords", []))
            if isinstance(raw_terms, str):
                raw_terms = [raw_terms]
            if not isinstance(raw_terms, list):
                raw_terms = []

            parsed_map[patent_id] = self._postprocess_terms(raw_terms)
            covered_ids.add(patent_id)

        return parsed_map, covered_ids

    def _estimate_max_tokens(self, patent_count: int) -> int:
        base = 180 + patent_count * 140
        return max(320, min(2200, base))

    def _build_request_batches(
        self,
        patent_inputs: Sequence[object],
        start_idx: int,
    ) -> List[List[Dict[str, str]]]:
        batches: List[List[Dict[str, str]]] = []
        current_batch: List[Dict[str, str]] = []
        current_chars = 0

        for offset, patent_input in enumerate(patent_inputs):
            if isinstance(patent_input, dict):
                title = str(patent_input.get("title", "")).strip()
                abstract = str(patent_input.get("abstract", "")).strip()
            else:
                title = ""
                abstract = str(patent_input).strip()

            patent_item = {
                "id": f"P{start_idx + offset + 1:05d}",
                "title": title,
                "abstract": abstract,
            }
            payload_chars = len(title) + len(abstract)

            should_flush = (
                current_batch
                and (
                    len(current_batch) >= self.config.patents_per_request
                    or current_chars + payload_chars > self.config.max_chars_per_request
                )
            )
            if should_flush:
                batches.append(current_batch)
                current_batch = []
                current_chars = 0

            current_batch.append(patent_item)
            current_chars += payload_chars

        if current_batch:
            batches.append(current_batch)

        return batches

    async def _extract_patent_batch(
        self,
        patent_batch: Sequence[Dict[str, str]],
    ) -> List[List[str]]:
        expected_ids = [item["id"] for item in patent_batch]
        messages = self._create_extraction_prompt(patent_batch)
        response = await self._call_llm_api(
            messages,
            max_tokens=self._estimate_max_tokens(len(patent_batch)),
        )
        try:
            parsed_map, covered_ids = self._parse_batch_response(response, expected_ids)
        except Exception as exc:
            raise BatchExtractionFormatError(str(exc)) from exc
        if len(covered_ids) != len(expected_ids):
            raise BatchExtractionFormatError(
                f"批量响应覆盖不完整: expected={len(expected_ids)}, got={len(covered_ids)}"
            )
        return [parsed_map[patent_id] for patent_id in expected_ids]

    async def _extract_patent_batch_with_fallback(
        self,
        patent_batch: Sequence[Dict[str, str]],
    ) -> List[List[str]]:
        try:
            return await self._extract_patent_batch(patent_batch)
        except BatchExtractionFormatError as exc:
            if len(patent_batch) == 1:
                logger.warning(
                    "单条专利提取失败，返回空术语。id=%s error=%s",
                    patent_batch[0]["id"],
                    exc,
                )
                return [[]]

            self.stats["fallback_splits"] += 1
            mid = max(1, len(patent_batch) // 2)
            left = await self._extract_patent_batch_with_fallback(patent_batch[:mid])
            right = await self._extract_patent_batch_with_fallback(patent_batch[mid:])
            return left + right

    async def _recover_empty_patent(self, patent: Dict[str, str]) -> List[str]:
        self.stats["empty_recovery_calls"] += 1
        response = await self._call_llm_api(
            self._create_recovery_prompt(patent),
            max_tokens=420,
        )
        data = safe_json_parse(response)
        terms = data.get("terms", [])
        if isinstance(terms, str):
            terms = [terms]
        if not isinstance(terms, list):
            return []
        return self._postprocess_terms(terms)

    async def extract_terms_batch(self, patent_inputs: List[object], checkpoint_file: str = None,
                                   model_info: dict = None, on_batch_done=None) -> List[List[str]]:
        from .terminal import C, safe_print
        import sys

        total = len(patent_inputs)
        results = []
        start_offset = 0
        start_time = asyncio.get_event_loop().time()
        last_checkpoint_processed = 0

        if checkpoint_file:
            checkpoint_path = Path(checkpoint_file)
            if checkpoint_path.exists():
                try:
                    with open(checkpoint_path, 'r', encoding='utf-8') as f:
                        checkpoint_data = json.load(f)
                        results = checkpoint_data.get('results', [])
                        start_offset = len(results)
                        last_checkpoint_processed = start_offset
                        safe_print(f"\n  {C.c(C.YELLOW, '⚡ 断点续传')}: 从第 {start_offset} 个专利继续")
                except Exception as e:
                    safe_print(f"\n  {C.c(C.YELLOW, '⚠')} 无法加载断点: {e}")

        progress_batch_size = max(
            self.config.progress_batch_size,
            self.config.patents_per_request,
        )

        for i in range(start_offset, total, progress_batch_size):
            batch = patent_inputs[i:i + progress_batch_size]
            request_batches = self._build_request_batches(batch, start_idx=i)
            request_results = await asyncio.gather(
                *[
                    self._extract_patent_batch_with_fallback(patent_batch)
                    for patent_batch in request_batches
                ]
            )
            batch_results = [terms for sub_batch in request_results for terms in sub_batch]

            empty_indices = [idx for idx, terms in enumerate(batch_results) if not terms]
            if empty_indices:
                recovery_inputs = []
                for idx in empty_indices:
                    patent_input = batch[idx]
                    if isinstance(patent_input, dict):
                        recovery_inputs.append(patent_input)
                    else:
                        recovery_inputs.append({"title": "", "abstract": str(patent_input)})

                recovery_results = await asyncio.gather(
                    *[self._recover_empty_patent(item) for item in recovery_inputs],
                    return_exceptions=True,
                )

                for empty_idx, recovered in zip(empty_indices, recovery_results):
                    if isinstance(recovered, Exception):
                        continue
                    if recovered:
                        batch_results[empty_idx] = recovered
                        self.stats["empty_recovered_patents"] += 1

            results.extend(batch_results)

            processed = min(i + len(batch_results), total)
            elapsed = asyncio.get_event_loop().time() - start_time
            speed = (processed - start_offset) / elapsed if elapsed > 0 else 0
            remaining = (total - processed) / speed if speed > 0 else 0
            progress_pct = (processed / total * 100) if total > 0 else 0

            est_input_tokens = processed * 360
            est_output_tokens = sum(len(terms) * 10 for terms in results)
            total_terms = sum(len(terms) for terms in results)
            avg_terms = total_terms / processed if processed > 0 else 0

            cost = 0
            if model_info:
                cost = (est_input_tokens / 1_000_000) * model_info['input_price'] + \
                       (est_output_tokens / 1_000_000) * model_info['output_price']

            safe_print(f"\n  📊 进度: {C.c(C.BOLD, f'{processed:,}/{total:,}')} 专利  "
                      f"📈 进度: {C.c(C.GREEN, f'{progress_pct:.1f}%')}")
            safe_print(f"  ⏱️ 耗时: {self._format_time(elapsed)}  "
                      f"🚀 {C.c(C.YELLOW, f'{speed:.2f}')} it/s  "
                      f"⏳ 剩余: {self._format_time(remaining)}")
            safe_print(f"  💬 Tokens: {C.c(C.CYAN, f'{(est_input_tokens + est_output_tokens) // 1000}K')}  "
                      f"💰 花费: {C.c(C.YELLOW, f'¥{cost:.2f}')}  "
                      f"📝 平均术语: {C.c(C.MAGENTA, f'{avg_terms:.1f}')}/专利")
            safe_print(f"  🧠 请求: {C.c(C.CYAN, str(self.stats['api_calls']))} 次  "
                      f"📦 批量: {C.c(C.GREEN, f'{len(request_batches)} 组')}  "
                      f"🛟 回退拆分: {C.c(C.YELLOW, str(self.stats['fallback_splits']))} 次")
            safe_print(f"  ♻️ 空结果恢复: {C.c(C.GREEN, str(self.stats['empty_recovered_patents']))} 个  "
                      f"🔁 恢复请求: {C.c(C.CYAN, str(self.stats['empty_recovery_calls']))} 次")

            bar_width = 60
            filled = int(bar_width * processed / total)
            bar = '█' * filled + '░' * (bar_width - filled)
            sys.stdout.write(f"\r  进度: [{bar}] {progress_pct:.1f}%")
            sys.stdout.flush()

            if checkpoint_file and processed - last_checkpoint_processed >= 500:
                try:
                    with open(checkpoint_file, 'w', encoding='utf-8') as f:
                        json.dump({'results': results, 'processed': processed}, f)
                    last_checkpoint_processed = processed
                except Exception:
                    pass

            if on_batch_done:
                if asyncio.iscoroutinefunction(on_batch_done):
                    await on_batch_done(i, batch_results)
                else:
                    on_batch_done(i, batch_results)

        if checkpoint_file:
            try:
                Path(checkpoint_file).unlink(missing_ok=True)
            except Exception:
                pass

        safe_print("\n")
        return results

    @staticmethod
    def _format_time(seconds: float) -> str:
        if seconds < 60:
            return f"{int(seconds)}s"
        elif seconds < 3600:
            return f"{int(seconds // 60)}m{int(seconds % 60)}s"
        else:
            return f"{int(seconds // 3600)}h{int((seconds % 3600) // 60)}m"
