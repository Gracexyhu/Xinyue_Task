"""
LLM-as-Judge 技术术语验证
在这里，我们设置一个多维度的评分机制：
1. 技术性判断（是否为真实技术术语）
2. 领域分类（所属技术领域）
3. 置信度评分（0-1连续分数）
4. 验证理由（可解释性）
"""

import asyncio
import aiohttp
import sqlite3
import logging
import sys
import time
import json
from typing import List, Dict, Optional
from pathlib import Path

logger = logging.getLogger(__name__)


def _fmt_time(seconds: float) -> str:
    if seconds < 60:
        return f"{int(seconds)}s"
    elif seconds < 3600:
        return f"{int(seconds // 60)}m{int(seconds % 60)}s"
    return f"{int(seconds // 3600)}h{int((seconds % 3600) // 60)}m"


class EnhancedLLMValidator:

    def __init__(self, api_key: str, api_base_url: str, model: str, cache_db_path: str = "cache/llm_enhanced_cache.db"):
        self.api_key = api_key
        self.api_base_url = api_base_url
        self.model = model
        self.cache_db_path = cache_db_path
        self.session: Optional[aiohttp.ClientSession] = None

        # 初始化 cache
        self._init_cache_db()

        self.stats = {
            'cache_hits': 0,
            'cache_misses': 0,
            'api_calls': 0,
            'verified_terms': 0,
            'avg_confidence': 0.0
        }

    def _init_cache_db(self):
        """初始化 SQLite"""
        cache_path = Path(self.cache_db_path)
        cache_path.parent.mkdir(parents=True, exist_ok=True)

        conn = sqlite3.connect(self.cache_db_path)
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS llm_enhanced_cache (
                term TEXT PRIMARY KEY,
                is_valid INTEGER NOT NULL,
                confidence REAL NOT NULL,
                category TEXT,
                subcategory TEXT,
                reason TEXT,
                technical_level TEXT,
                timestamp INTEGER
            )
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_llm_enhanced_term ON llm_enhanced_cache(term)
        """)

        conn.commit()
        conn.close()

        logger.info(f"Enhanced LLM cache initialized at {self.cache_db_path}")

    async def __aenter__(self):
        self.session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=60)
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

        # 计算平均置信度
        if self.stats['verified_terms'] > 0:
            conn = sqlite3.connect(self.cache_db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT AVG(confidence) FROM llm_enhanced_cache WHERE is_valid = 1")
            avg_conf = cursor.fetchone()[0]
            conn.close()
            self.stats['avg_confidence'] = avg_conf if avg_conf else 0.0

        logger.info(f"Enhanced LLM Validator statistics:")
        logger.info(f"  Cache hits: {self.stats['cache_hits']}")
        logger.info(f"  Cache misses: {self.stats['cache_misses']}")
        logger.info(f"  API calls: {self.stats['api_calls']}")
        logger.info(f"  Verified terms: {self.stats['verified_terms']}")
        logger.info(f"  Avg confidence: {self.stats['avg_confidence']:.3f}")

    def _check_cache(self, term: str) -> Optional[Dict]:
        conn = sqlite3.connect(self.cache_db_path)
        cursor = conn.cursor()

        cursor.execute("""
            SELECT is_valid, confidence, category, subcategory, reason, technical_level
            FROM llm_enhanced_cache WHERE term = ?
        """, (term,))

        result = cursor.fetchone()
        conn.close()

        if result:
            self.stats['cache_hits'] += 1
            return {
                'is_valid': bool(result[0]),
                'confidence': result[1],
                'category': result[2],
                'subcategory': result[3],
                'reason': result[4],
                'technical_level': result[5]
            }

        self.stats['cache_misses'] += 1
        return None

    def _update_cache(self, term: str, validation_result: Dict):
        """更新结果"""
        conn = sqlite3.connect(self.cache_db_path)
        cursor = conn.cursor()

        cursor.execute("""
            INSERT OR REPLACE INTO llm_enhanced_cache
            (term, is_valid, confidence, category, subcategory, reason, technical_level, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            term,
            int(validation_result['is_valid']),
            validation_result['confidence'],
            validation_result.get('category', ''),
            validation_result.get('subcategory', ''),
            validation_result.get('reason', ''),
            validation_result.get('technical_level', ''),
            int(time.time())
        ))

        conn.commit()
        conn.close()

    async def _validate_with_llm(self, terms: List[str]) -> List[Dict]:
        if not self.session:
            raise RuntimeError("Session not initialized")

        self.stats['api_calls'] += 1

        try:
            system_prompt = """你是世界顶级的技术术语验证专家，具有深厚的工程、科学和专利领域知识。

你的任务是对给定的术语进行多维度验证，判断其是否为真实的技术术语。

验证维度：
1. **技术性（Technicality）**：是否为具体的技术概念、设备、方法、材料或工艺
2. **专业性（Specificity）**：是否具有明确的技术含义，而非通用词汇
3. **领域归属（Domain）**：所属的技术领域和子领域
4. **技术层级（Level）**：基础理论/应用技术/工程实现

判断标准：
✓ 真实技术术语：
  - 科学概念：量子纠缠、卷积神经网络、基因编辑
  - 工程设备：光刻机、传感器、FPGA
  - 技术方法：深度学习、化学气相沉积、FRFT
  - 专业材料：石墨烯、聚醚砜树脂、纳米材料
  - 技术标准：IPv6、5G、HTTPS

✗ 非技术术语：
  - 专利套话：本发明、一种装置、实施例、有益效果
  - 通用词汇：方法、系统、装置、技术、优化
  - 形容词：新型、高效、先进、改进
  - 动词短语：提供、实现、包括、能够

输出格式（严格JSON）：
{
  "validations": [
    {
      "term": "术语",
      "is_valid": true/false,
      "confidence": 0.0-1.0,
      "category": "主要领域",
      "subcategory": "子领域",
      "technical_level": "theory/application/engineering",
      "reason": "简短判断理由（1-2句话）"
    }
  ]
}

要求：
- confidence必须是0-1之间的小数，反映你的判断确信度
- 对于明显的技术术语，confidence应≥0.8
- 对于边缘情况，confidence在0.4-0.7之间
- reason必须简洁明确，说明判断依据"""

            terms_text = "\n".join([f"{i+1}. {term}" for i, term in enumerate(terms)])
            user_prompt = f"""请验证以下术语：

{terms_text}

返回JSON格式的验证结果："""

            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ]

            payload = {
                "model": self.model,
                "messages": messages,
                "temperature": 0.1,
                "max_tokens": 3000
            }

            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }

            async with self.session.post(
                f"{self.api_base_url}/chat/completions",
                json=payload,
                headers=headers
            ) as response:
                if response.status == 200:
                    data = await response.json()
                    content = data['choices'][0]['message']['content']

                    parsed = self._safe_json_parse(content)
                    validations = parsed.get('validations', [])

                    for v in validations:
                        if v.get('is_valid', False) and v.get('confidence', 0) >= 0.5:
                            self.stats['verified_terms'] += 1

                    return validations

                else:
                    logger.error(f"LLM API error: {response.status}")
                    return []

        except Exception as e:
            logger.error(f"LLM validation failed: {e}")
            return []

    def _safe_json_parse(self, content: str) -> Dict:
        import re

        try:
            return json.loads(content)
        except:
            pass

        json_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', content, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(1))
            except:
                pass

        json_match = re.search(r'\{.*"validations".*\}', content, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(0))
            except:
                pass

        logger.warning(f"Failed to parse JSON from LLM response: {content[:200]}")
        return {"validations": []}

    async def validate_terms(self, terms: List[str]) -> List[Dict]:
        """
        我们的并发策略是5路并发 × 10术语/批，也就是同时处理50术语，
        每处理50术语打印一次进度。
        """
        from .terminal import C, safe_print
        from .yunwu_pricing import YUNWU_MODELS_WITH_PRICING

        model_info = next(
            (m for m in YUNWU_MODELS_WITH_PRICING if m["name"] == self.model), None
        )

        unique_terms = list(dict.fromkeys(terms))
        total = len(unique_terms)
        results = []

        # 先查缓存
        uncached = []
        for term in unique_terms:
            cached = self._check_cache(term)
            if cached:
                results.append({"term": term, **cached, "from_cache": True})
            else:
                uncached.append(term)

        if not uncached:
            safe_print(f"  {C.c(C.GREEN, '✓')} 全部命中缓存 ({total} 个术语)")
            return results

        safe_print(f"  {C.c(C.CYAN, 'ℹ')} 缓存命中 {total - len(uncached)} 个，"
                   f"需调用API验证 {C.c(C.BOLD, len(uncached))} 个术语")

        # 并发参数
        BATCH   = 10   # 单次API调用术语数
        CONCUR  = 5    # 并发API调用数
        CHUNK   = BATCH * CONCUR  # 每轮处理50个术语

        sem = asyncio.Semaphore(CONCUR)
        start_t = asyncio.get_event_loop().time()
        done_count = 0

        async def _call_one_batch(batch: List[str]) -> List[Dict]:
            async with sem:
                return await self._validate_with_llm(batch)

        for chunk_start in range(0, len(uncached), CHUNK):
            chunk = uncached[chunk_start: chunk_start + CHUNK]
            sub_batches = [chunk[i: i + BATCH] for i in range(0, len(chunk), BATCH)]

            batch_results = await asyncio.gather(
                *[_call_one_batch(b) for b in sub_batches]
            )

            for sub_result in batch_results:
                for v in sub_result:
                    term = v.get("term")
                    if term:
                        self._update_cache(term, v)
                        results.append({**v, "from_cache": False})

            done_count += len(chunk)
            elapsed = asyncio.get_event_loop().time() - start_t
            speed = done_count / elapsed if elapsed > 0 else 0
            remaining = (len(uncached) - done_count) / speed if speed > 0 else 0
            pct = done_count / len(uncached) * 100

            # 估算验证阶段成本（约30 input + 50 output tokens/术语）
            cost_str = ""
            if model_info:
                est_cost = (
                    (done_count * 30 / 1_000_000) * model_info["input_price"]
                    + (done_count * 50 / 1_000_000) * model_info["output_price"]
                )
                cost_str = f"  💰 花费: {C.c(C.YELLOW, f'¥{est_cost:.3f}')}"

            safe_print(
                f"\n  📊 进度: {C.c(C.BOLD, f'{done_count:,}/{len(uncached):,}')} 术语  "
                f"📈 {C.c(C.GREEN, f'{pct:.1f}%')}"
            )
            safe_print(
                f"  ⏱️ 耗时: {_fmt_time(elapsed)}  "
                f"🚀 {C.c(C.YELLOW, f'{speed:.1f}')} 术语/s  "
                f"⏳ 剩余: {_fmt_time(remaining)}{cost_str}"
            )
            bar_w = 60
            filled = int(bar_w * done_count / len(uncached))
            bar = "█" * filled + "░" * (bar_w - filled)
            sys.stdout.write(f"\r  进度: [{bar}] {pct:.1f}%")
            sys.stdout.flush()

        safe_print("\n")
        return results

    def get_stats(self) -> Dict:
        return self.stats.copy()
