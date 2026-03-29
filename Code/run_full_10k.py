"""
专利术语提取与验证系统 - 馨月 for Prof.Zhu & Dr.Guo
Patent Term Extraction & Validation System
"""

import asyncio
import sys
import time
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Tuple
import json
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))

from src.data_loader import PatentDataLoader
from src.extractor import AsyncTermExtractor
from src.enhanced_llm_validator import EnhancedLLMValidator
from src.wipo_validator import WIPOValidator
from src.adaptive_threshold import AdaptiveThresholdCalculator
from src.config import Config
from src.terminal import C, safe_print, aligned_row, print_section_header, print_subsection
from src.yunwu_pricing import YUNWU_MODELS_WITH_PRICING, estimate_cost
from src.excel_writer import ExcelReportWriter

# 实测标定的 token 数（Gemini Flash Lite, 10k专利）
_INPUT_TOKENS_PER_PATENT  = 523
_OUTPUT_TOKENS_PER_PATENT = 103


def _fmt_time(s: float) -> str:
    if s < 60:    return f"{int(s)}s"
    if s < 3600:  return f"{int(s//60)}m{int(s%60)}s"
    return f"{int(s//3600)}h{int((s%3600)//60)}m"

# 模型选择

def select_model() -> str:
    print_section_header("🤖  模型选择", 80)
    safe_print(f"{C.c(C.CYAN, '可用模型列表')} (按成本排序):")

    budget_models   = [m for m in YUNWU_MODELS_WITH_PRICING if m['estimated_total_10k'] <  3]
    balanced_models = [m for m in YUNWU_MODELS_WITH_PRICING if 3 <= m['estimated_total_10k'] < 15]
    premium_models  = [m for m in YUNWU_MODELS_WITH_PRICING if m['estimated_total_10k'] >= 15]

    def _print_group(models, start_i, label_color, label):
        safe_print(f"{C.c(label_color, label)}:")
        for i, m in enumerate(models, start_i):
            stars      = "★" * int(m['tier'][0]) if m['tier'][0].isdigit() else m['tier']
            name       = m['display_name'].replace(' (DEFAULT)', '')
            is_default = '(DEFAULT)' in m['display_name']
            suffix     = f" ⭐{C.c(C.CYAN, '(DEFAULT)')}" if is_default else ""
            cost_str   = f"RMB{m['estimated_total_10k']:>5.2f}"
            out_fmt    = f"{m['output_price']:.2f}" if m['output_price'] >= 10 else f"{m['output_price']:.3f}"
            safe_print(
                f"   {i:2d}. {C.c(C.CYAN, name):<45} "
                f"预估: {C.c(C.YELLOW, cost_str)}  "
                f"输入: RMB{m['input_price']:.3f}/M  "
                f"输出: RMB{out_fmt}/M  "
                f"{C.c(C.DIM, stars)}{suffix}"
            )

    _print_group(budget_models,   1,
                 C.GREEN,   f"💰 经济型 (RMB3以下/10k专利)")
    _print_group(balanced_models, len(budget_models) + 1,
                 C.YELLOW,  f"⚖️  平衡型 (RMB3-15/10k专利)")
    _print_group(premium_models,  len(budget_models) + len(balanced_models) + 1,
                 C.MAGENTA, f"👑 旗舰型 (RMB15+/10k专利)")

    safe_print(f"{C.c(C.DIM, '─' * 80)}")
    safe_print(f"{C.c(C.YELLOW, '💡 提示')}: ⭐ 默认推荐  |  预估基于10k专利实测数据  |  ★ 质量等级")

    all_models  = budget_models + balanced_models + premium_models
    default_idx = next(
        (i + 1 for i, m in enumerate(all_models) if '(DEFAULT)' in m.get('display_name', '')), 1
    )

    while True:
        try:
            choice = input(f"\n请选择模型编号 (1-{len(all_models)}) [默认: {default_idx}]: ").strip()
            if not choice:
                choice = str(default_idx)
            idx = int(choice) - 1
            if 0 <= idx < len(all_models):
                selected  = all_models[idx]
                cost_str  = f"RMB{selected['estimated_total_10k']:.2f}"
                safe_print(f"\n{C.c(C.GREEN, '✓')} 已选择: "
                           f"{C.c(C.BOLD, selected['display_name'].replace(' (DEFAULT)', ''))}")
                safe_print(f"  预估成本: {C.c(C.YELLOW, cost_str)} / 10k专利")
                return selected['name']
            safe_print(f"{C.c(C.RED, '✗')} 无效选择，请输入 1-{len(all_models)}")
        except ValueError:
            safe_print(f"{C.c(C.RED, '✗')} 请输入有效数字")
        except KeyboardInterrupt:
            safe_print(f"\n\n{C.c(C.YELLOW, '已取消')}")
            sys.exit(0)


# 处理参数设置

def select_options(checkpoint_path: Path, total_patents: int = 10000) -> Dict:
    """
      extract_count   : int   要处理的专利数
      resume          : bool  是否断点续传
      enable_validate : bool  是否开启验证
      validate_ratio  : float 验证比例 (0.1-1.0)，全量时为 1.0
    """
    print_section_header("⚙️   处理参数设置", 80)

    # 提取范围
    already = 0
    if checkpoint_path.exists():
        try:
            with open(checkpoint_path, 'r', encoding='utf-8') as f:
                already = json.load(f).get('processed', 0)
        except Exception:
            pass

    safe_print(f"{C.c(C.CYAN, '提取范围')}:")
    safe_print(f"  1. 全量提取 ({total_patents:,} 个专利)")
    safe_print(f"  2. 自定义数量")
    if already > 0:
        safe_print(f"  3. {C.c(C.YELLOW, '断点续传')} (已完成 {already:,} 个，"
                   f"从第 {already + 1:,} 个继续)")
    has_resume = already > 0
    max_choice = 3 if has_resume else 2

    while True:
        try:
            raw = input(f"请选择提取范围 [默认: 1]: ").strip() or "1"
            c = int(raw)
            if c == 1:
                extract_count, resume = total_patents, False
                safe_print(f"  {C.c(C.GREEN, '✓')} 全量提取 {total_patents:,} 个专利")
                break
            elif c == 2:
                while True:
                    try:
                        n = int(input(f"  请输入专利数量 (1-{total_patents}) [默认: 1000]: ").strip() or "1000")
                        extract_count = max(1, min(total_patents, n))
                        resume = False
                        safe_print(f"  {C.c(C.GREEN, '✓')} 将处理前 {extract_count:,} 个专利")
                        break
                    except ValueError:
                        safe_print(f"  {C.c(C.RED, '✗')} 请输入有效数字")
                break
            elif c == 3 and has_resume:
                extract_count, resume = total_patents, True
                safe_print(f"  {C.c(C.GREEN, '✓')} 断点续传：从第 {already + 1:,} 个专利继续")
                break
            else:
                safe_print(f"  {C.c(C.RED, '✗')} 请输入 1-{max_choice}")
        except ValueError:
            safe_print(f"  {C.c(C.RED, '✗')} 请输入有效数字")
        except KeyboardInterrupt:
            safe_print(f"\n\n{C.c(C.YELLOW, '已取消')}")
            sys.exit(0)

    # 验证开关
    safe_print(f"\n{C.c(C.CYAN, '验证阶段')}:")
    raw_v = input("是否开启验证阶段？[Y/n]: ").strip().lower()
    enable_validate = raw_v not in ('n', 'no')

    validate_ratio = 1.0
    if enable_validate:
        safe_print(f"  {C.c(C.GREEN, '✓')} 验证阶段已开启")
        safe_print(f"  验证策略:")
        safe_print(f"    1. 抽样验证 (自定义比例)")
        safe_print(f"    2. 全量验证 (验证所有术语)")
        vstrat = input("  请选择验证策略 [默认: 1]: ").strip() or "1"
        if vstrat == "1":
            while True:
                try:
                    r = float(input("  请输入验证比例 (0.1-1.0) [默认: 0.3]: ").strip() or "0.3")
                    validate_ratio = max(0.1, min(1.0, r))
                    safe_print(f"  {C.c(C.GREEN, '✓')} 将验证 {validate_ratio * 100:.0f}% 的术语")
                    break
                except ValueError:
                    validate_ratio = 0.3
                    safe_print(f"  {C.c(C.YELLOW, '⚠')} 输入无效，使用默认值 30%")
                    break
        else:
            validate_ratio = 1.0
            safe_print(f"  {C.c(C.GREEN, '✓')} 全量验证（所有术语）")
    else:
        safe_print(f"  {C.c(C.YELLOW, '⚠')} 验证阶段已跳过，仅保存提取结果")

    return {
        'extract_count':   extract_count,
        'resume':          resume,
        'enable_validate': enable_validate,
        'validate_ratio':  validate_ratio,
    }


def print_banner(model: str, opts: Dict):
    model_info = next((m for m in YUNWU_MODELS_WITH_PRICING if m['name'] == model), None)
    n = opts['extract_count']

    print_section_header("📊  专利术语提取与验证系统", 80)
    safe_print(f"{C.BOLD}    任务配置确认{C.RESET}")
    safe_print(f"{C.c(C.DIM, '─' * 80)}")

    COL = 12
    val_str = (
        f"{opts['validate_ratio']*100:.0f}% 抽样" if opts['validate_ratio'] < 1.0
        else "全量"
    ) if opts['enable_validate'] else C.c(C.YELLOW, "已跳过")

    lines = [
        aligned_row("语言模型：",
                    C.c(C.CYAN, model_info['display_name'].replace(' (DEFAULT)', '') if model_info else model), COL),
        aligned_row("处理专利：", f"{C.c(C.GREEN, str(n))} 个", COL),
        aligned_row("提取方式：",
                    f"{C.c(C.YELLOW, '断点续传')}" if opts['resume'] else "全新开始", COL),
        aligned_row("验证阶段：", val_str, COL),
        aligned_row("阈值策略：", f"{C.c(C.GREEN, '自适应')} (基准: 0.40)", COL),
    ]

    if model_info:
        est_cost = (
            (n * _INPUT_TOKENS_PER_PATENT  / 1_000_000) * model_info['input_price']
            + (n * _OUTPUT_TOKENS_PER_PATENT / 1_000_000) * model_info['output_price']
        )
        lines.append(aligned_row("预估成本：",
                     f"{C.c(C.YELLOW, f'RMB{est_cost:.3f}')} "
                     f"({C.c(C.DIM, f'RMB{est_cost/n:.5f}/专利')})", COL))

    safe_print("\n".join(lines))
    safe_print(f"{C.c(C.DIM, '─' * 80)}")

# 主流程

async def main():
    MODEL = select_model()

    API_KEY      = "sk-G9R5TCm5lnWwL4Rahq8VpErYjf0XAAS3jTH61GgAoPPu9SqP"
    API_BASE_URL = "https://api.wlai.vip/v1"
    INPUT_FILE   = "test_10K.parquet"
    MAX_PATENTS  = 10000
    BATCH_SIZE   = 50
    OUTPUT_DIR   = Path("results")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    checkpoint_path = OUTPUT_DIR / "extraction_checkpoint.json"
    opts = select_options(checkpoint_path, total_patents=MAX_PATENTS)

    print_banner(MODEL, opts)

    # [1] 加载数据
    steps = 4 if opts['enable_validate'] else 3
    already_extracted = 0
    if checkpoint_path.exists():
        try:
            with open(checkpoint_path, 'r', encoding='utf-8') as f:
                already_extracted = json.load(f).get('processed', 0)
        except Exception:
            pass

    print_subsection(f"[1/{steps}] 加载专利数据", 80)
    loader = PatentDataLoader(INPUT_FILE)
    loader.load_parquet(limit=opts['extract_count'])
    loader.preprocess_abstracts()
    all_patents = loader.get_patent_data()

    safe_print(f"  {C.c(C.GREEN, '✓')} 已加载 {C.c(C.BOLD, len(all_patents))} 个专利")
    safe_print(f"  {C.c(C.GREEN, '✓')} 已提取 {C.c(C.BOLD, already_extracted)} 个专利")
    safe_print(f"  {C.c(C.GREEN, '✓')} 已验证 {C.c(C.BOLD, 0)} 个专利")

    # [2] 初始化组件
    print_subsection(f"[2/{steps}] 初始化系统组件", 80)

    config = Config(
        api_key=API_KEY,
        api_base_url=API_BASE_URL,
        model=MODEL,
        max_concurrent=12,
        batch_size=BATCH_SIZE,
        patents_per_request=8,
        max_chars_per_request=2800,
        progress_batch_size=200,
    )
    extractor           = AsyncTermExtractor(config)
    llm_validator       = EnhancedLLMValidator(API_KEY, API_BASE_URL, MODEL)
    wipo_validator      = WIPOValidator(rate_limit=20)
    threshold_calc      = AdaptiveThresholdCalculator(base_threshold=0.40)
    model_info          = next((m for m in YUNWU_MODELS_WITH_PRICING if m['name'] == MODEL), None)

    safe_print(f"  {C.c(C.GREEN, '✓')} 术语提取器")
    if opts['enable_validate']:
        safe_print(f"  {C.c(C.GREEN, '✓')} LLM验证器")
        safe_print(f"  {C.c(C.GREEN, '✓')} WIPO验证器")
        safe_print(f"  {C.c(C.GREEN, '✓')} 自适应阈值计算器")

    # 如果不续传，清除旧断点
    if not opts['resume'] and checkpoint_path.exists():
        checkpoint_path.unlink(missing_ok=True)

    # Excel Writer，在这里我们流式写入，提取阶段每100专利落盘
    timestamp  = datetime.now().strftime('%Y%m%d_%H%M')
    excel_file = OUTPUT_DIR / "results.xlsx"
    json_file  = OUTPUT_DIR / "results.json"

    excel_writer = ExcelReportWriter(str(excel_file), enable_validation=opts['enable_validate'])
    safe_print(f"  {C.c(C.GREEN, '✓')} Excel报告: {C.c(C.DIM, str(excel_file))}")

    start_time       = time.time()
    extraction_time  = 0
    llm_val_time     = 0
    wipo_val_time    = 0

    # Excel 流式回调
    async def on_batch_done(batch_start_idx: int, batch_results: List[List[str]]):
        patents_batch = all_patents[batch_start_idx: batch_start_idx + len(batch_results)]
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            None, excel_writer.append_patents, patents_batch, batch_results, batch_start_idx
        )

    try:
        ctx_managers = [extractor]
        if opts['enable_validate']:
            ctx_managers += [llm_validator, wipo_validator]

        async with extractor:
            if opts['enable_validate']:
                async with llm_validator, wipo_validator:
                    await _run_pipeline(
                        all_patents, extractor, llm_validator, wipo_validator,
                        threshold_calc, model_info, opts, steps,
                        checkpoint_path, OUTPUT_DIR, excel_writer, json_file,
                        start_time, on_batch_done,
                    )
            else:
                await _run_pipeline(
                    all_patents, extractor, None, None,
                    threshold_calc, model_info, opts, steps,
                    checkpoint_path, OUTPUT_DIR, excel_writer, json_file,
                    start_time, on_batch_done,
                )

    except Exception as e:
        safe_print(f"\n{C.c(C.RED, '✗ 错误')}: {str(e)}")
        import traceback
        traceback.print_exc()


async def _run_pipeline(
    all_patents, extractor, llm_validator, wipo_validator,
    threshold_calc, model_info, opts, steps,
    checkpoint_path, output_dir: Path, excel_writer: ExcelReportWriter, json_file: Path,
    start_time: float, on_batch_done,
):
    DATASET_SIZE = len(all_patents)

    # [3] 提取
    print_subsection(f"[3/{steps}] 提取术语 ({DATASET_SIZE:,} 个专利)", 80)

    extraction_start = time.time()
    patent_inputs = [
        {"title": title, "abstract": abstract}
        for _, title, abstract in all_patents
    ]
    extracted_terms_list = await extractor.extract_terms_batch(
        patent_inputs,
        checkpoint_file=str(checkpoint_path),
        model_info=model_info,
        on_batch_done=on_batch_done,
    )

    all_terms = []
    patents_with_terms = 0
    for terms in extracted_terms_list:
        all_terms.extend(terms)
        if terms:
            patents_with_terms += 1
    unique_terms = list(dict.fromkeys(all_terms))
    extraction_time = time.time() - extraction_start
    empty_patents = DATASET_SIZE - patents_with_terms

    safe_print(f"  {C.c(C.GREEN, '✓')} 提取完成")
    safe_print(f"    有术语专利: {C.c(C.CYAN, patents_with_terms):>6} 个")
    safe_print(f"    空术语专利: {C.c(C.YELLOW, empty_patents)} 个")
    safe_print(f"    总术语数: {C.c(C.CYAN, len(all_terms))} | "
               f"唯一术语: {C.c(C.CYAN, len(unique_terms))} | "
               f"耗时: {C.c(C.DIM, f'{extraction_time:.1f}s')}")

    # [4] 验证（可选）
    final_results: List[Dict] = []
    verified_count   = 0
    validated_count  = 0   # 实际进入LLM验证的术语数
    llm_val_time     = 0.0
    wipo_val_time    = 0.0
    source_stats     = {'llm_only': 0, 'llm_wipo': 0}
    category_stats: Dict = {}
    avg_confidence   = 0.0
    terms_to_validate: List[str] = []
    term_verified_map: Dict[str, bool] = {}

    if opts['enable_validate'] and llm_validator is not None:
        print_subsection(f"[4/{steps}] 验证术语 (LLM + WIPO)", 80)

        validation_count  = int(len(unique_terms) * opts['validate_ratio'])
        terms_to_validate = (unique_terms[:validation_count]
                             if opts['validate_ratio'] < 1.0 else unique_terms)
        validated_count   = len(terms_to_validate)

        safe_print(f"  {C.c(C.YELLOW, '►')} LLM验证中"
                   f" ({validated_count}/{len(unique_terms)}个术语)...")
        llm_start    = time.time()
        llm_results  = await llm_validator.validate_terms(terms_to_validate)
        llm_map      = {r['term']: r for r in llm_results}
        llm_val_time = time.time() - llm_start
        safe_print(f"  {C.c(C.GREEN, '✓')} LLM验证完成 ({llm_val_time:.1f}s)")

        # WIPO 并发验证 (经过实测，这种10路并发的方式，比串行快 ~10x)
        wipo_limit = int(100 * opts['validate_ratio'])
        wipo_candidates = [
            t for t in terms_to_validate
            if llm_map.get(t, {}).get('is_valid', False)
        ][:wipo_limit]

        WIPO_CONCUR = 10
        WIPO_CHUNK  = WIPO_CONCUR * 3   # 每轮 30 个术语并发，然后打印进度
        wipo_sem    = asyncio.Semaphore(WIPO_CONCUR)

        async def _wipo_one(term: str):
            async with wipo_sem:
                try:    return await wipo_validator.validate_term(term)
                except Exception: return None

        safe_print(f"  {C.c(C.YELLOW, '►')} WIPO验证中 "
                   f"({len(wipo_candidates)}个术语，{WIPO_CONCUR}路并发)...")
        wipo_results = []
        wipo_start_t = time.time()

        for chunk_start in range(0, max(len(wipo_candidates), 1), WIPO_CHUNK):
            chunk      = wipo_candidates[chunk_start: chunk_start + WIPO_CHUNK]
            chunk_raw  = await asyncio.gather(*[_wipo_one(t) for t in chunk])
            wipo_results.extend([r for r in chunk_raw if r is not None])

            done      = min(chunk_start + WIPO_CHUNK, len(wipo_candidates))
            elapsed_w = time.time() - wipo_start_t
            speed_w   = done / elapsed_w if elapsed_w > 0 else 0
            remain_w  = (len(wipo_candidates) - done) / speed_w if speed_w > 0 else 0
            pct_w     = done / max(len(wipo_candidates), 1) * 100

            safe_print(
                f"\n  📊 进度: {C.c(C.BOLD, f'{done}/{len(wipo_candidates)}')} 术语  "
                f"📈 {C.c(C.GREEN, f'{pct_w:.1f}%')}"
            )
            safe_print(
                f"  ⏱️ 耗时: {_fmt_time(elapsed_w)}  "
                f"🚀 {C.c(C.YELLOW, f'{speed_w:.2f}')} 术语/s  "
                f"⏳ 剩余: {_fmt_time(remain_w)}"
            )
            bar_f  = int(60 * done / max(len(wipo_candidates), 1))
            bar    = "█" * bar_f + "░" * (60 - bar_f)
            sys.stdout.write(f"\r  进度: [{bar}] {pct_w:.1f}%")
            sys.stdout.flush()

        safe_print("\n")
        wipo_map      = {r['term']: r for r in wipo_results}
        wipo_val_time = time.time() - wipo_start_t
        safe_print(f"  {C.c(C.GREEN, '✓')} WIPO验证完成 ({wipo_val_time:.1f}s)")

        # 加权集成，这个只对实际验证的术语计算
        safe_print(f"\n  {C.c(C.YELLOW, '►')} 计算加权分数...")
        for term in terms_to_validate:
            llm_r  = llm_map.get(term, {})
            wipo_r = wipo_map.get(term, {})

            llm_conf  = llm_r.get('confidence', 0.0) if llm_r.get('is_valid', False) else 0.0
            wipo_conf = 1.0 if wipo_r.get('is_verified', False) else 0.0
            w_conf    = 0.75 * llm_conf + 0.25 * wipo_conf

            threshold = threshold_calc.calculate_threshold(
                term=term,
                category=llm_r.get('category'),
                subcategory=llm_r.get('subcategory'),
                llm_confidence=llm_conf,
                wipo_verified=wipo_r.get('is_verified', False),
                china_verified=False,
                scholar_verified=False,
            )
            is_verified = w_conf >= threshold
            if is_verified:
                verified_count += 1

            sources = []
            if llm_r.get('is_valid', False):
                sources.append('llm')
            if wipo_r.get('is_verified', False):
                sources.append('wipo')

            final_results.append({
                'term':                 term,
                'is_verified':          is_verified,
                'confidence':           w_conf,
                'threshold':            threshold,
                'verification_sources': ', '.join(sources) if sources else 'none',
                'category':             llm_r.get('category', ''),
                'subcategory':          llm_r.get('subcategory', ''),
                'technical_level':      llm_r.get('technical_level', ''),
                'reason':               llm_r.get('reason', ''),
            })

        confidences    = [r['confidence'] for r in final_results if r['is_verified']]
        avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0

        source_stats = {
            'llm_only': sum(1 for r in final_results
                            if r['is_verified'] and r['verification_sources'] == 'llm'),
            'llm_wipo': sum(1 for r in final_results
                            if r['is_verified'] and 'wipo' in r['verification_sources']),
        }
        for r in final_results:
            if r['is_verified'] and r.get('category'):
                cat = r['category']
                category_stats[cat] = category_stats.get(cat, 0) + 1

        # 回填 Excel 验证列
        term_verified_map = {r['term']: r['is_verified'] for r in final_results}
        excel_writer.update_validation_columns(extracted_terms_list, term_verified_map)

    # 成本监测，并统计
    total_time   = time.time() - start_time
    estimated_cost = 0.0
    if model_info:
        estimated_cost = (
            (DATASET_SIZE * _INPUT_TOKENS_PER_PATENT  / 1_000_000) * model_info['input_price']
            + (DATASET_SIZE * _OUTPUT_TOKENS_PER_PATENT / 1_000_000) * model_info['output_price']
        )

    # 打印结果
    print_section_header("📈  处理结果", 80)

    W = 22   # 标签列宽
    DIM = C.DIM

    def _row(label, value):
        pad = max(1, W - sum(2 if ord(c) > 0x2E7F else 1 for c in label))
        return f"  {label}{' ' * pad}{value}"

    def _sep():
        safe_print(f"  {C.c(DIM, '·' * 76)}")

    # 提取统计
    safe_print(f"\n  {C.c(C.CYAN, '▌ 提取统计')}")
    safe_print(_row("处理专利数：",
                    C.c(C.BOLD, f"{DATASET_SIZE:,}") + " 个"))
    safe_print(_row("提取术语总数：",
                    f"{len(all_terms):,} 个  "
                    f"{C.c(DIM, f'(唯一: {len(unique_terms):,}  '
                               f'均 {len(all_terms)/max(DATASET_SIZE,1):.1f} 个/专利)')}"))

    # 验证统计
    if opts['enable_validate']:
        _sep()
        safe_print(f"\n  {C.c(C.CYAN, '▌ 验证统计')}")
        cov_pct  = validated_count / max(len(unique_terms), 1) * 100
        pass_pct = verified_count  / max(validated_count,    1) * 100
        safe_print(_row("验证覆盖范围：",
                        f"{validated_count:,} / {len(unique_terms):,} 术语  "
                        f"{C.c(C.YELLOW, f'({cov_pct:.1f}%)')}"))
        safe_print(_row("验证通过：",
                        f"{C.c(C.GREEN, str(verified_count))} / {validated_count:,} 验证术语  "
                        f"{C.c(C.BOLD, f'({pass_pct:.1f}%)')}"))
        safe_print(_row("平均置信度：",
                        C.c(C.CYAN, f"{avg_confidence:.3f}")))

    # 耗时
    _sep()
    safe_print(f"\n  {C.c(C.CYAN, '▌ 性能')}")
    safe_print(_row("总耗时：",
                    f"{C.c(C.CYAN, f'{total_time:.1f}s')}  "
                    f"{C.c(DIM, f'({total_time/60:.1f} 分钟，单专利 {total_time/DATASET_SIZE:.2f}s)')}"))
    safe_print(_row("  提取阶段：",   C.c(DIM, f"{extraction_time:.1f}s")))
    if opts['enable_validate']:
        safe_print(_row("  LLM验证：",  C.c(DIM, f"{llm_val_time:.1f}s")))
        safe_print(_row("  WIPO验证：", C.c(DIM, f"{wipo_val_time:.1f}s")))

    # 成本
    _sep()
    safe_print(f"\n  {C.c(C.CYAN, '▌ 成本')}")
    safe_print(_row("预估总成本：",
                    f"{C.c(C.YELLOW, f'RMB {estimated_cost:.3f}')}  "
                    f"{C.c(DIM, f'(单专利 RMB {estimated_cost/DATASET_SIZE:.5f})')}"))
    safe_print("")

    if opts['enable_validate'] and category_stats:
        safe_print(f"  {C.c(C.CYAN, 'Top 10 分类')}:")
        sorted_cats = sorted(category_stats.items(), key=lambda x: x[1], reverse=True)[:10]
        for i, (cat, count) in enumerate(sorted_cats, 1):
            safe_print(f"  {i:2d}. {cat:<16} {C.c(C.GREEN, str(count))} 个术语")
    else:
        sorted_cats = []

    # 保存结果
    print_subsection("💾  保存结果", 80)

    # JSON
    results_data = {
        'metadata': {
            'model':             extractor.config.model,
            'dataset_size':      DATASET_SIZE,
            'timestamp':         datetime.now().isoformat(),
            'enable_validation': opts['enable_validate'],
        },
        'summary': {
            'dataset_size':         DATASET_SIZE,
            'total_terms':          len(all_terms),
            'unique_terms':         len(unique_terms),
            'patents_with_terms':   patents_with_terms,
            'empty_term_patents':   empty_patents,
            'validated_terms':      validated_count,
            'verified_terms':       verified_count       if opts['enable_validate'] else None,
            'verification_rate':    (verified_count / max(validated_count, 1))
                                    if opts['enable_validate'] else None,
            'coverage_rate':        (validated_count / max(len(unique_terms), 1))
                                    if opts['enable_validate'] else None,
            'avg_confidence':       avg_confidence,
            'total_time':           total_time,
            'extraction_time':      extraction_time,
            'llm_validation_time':  llm_val_time,
            'wipo_validation_time': wipo_val_time,
            'estimated_cost_cny':   estimated_cost,
        },
        'source_statistics':   source_stats,
        'category_statistics': dict(sorted_cats),
        'detailed_results':    final_results,
    }
    with open(json_file, 'w', encoding='utf-8') as f:
        json.dump(results_data, f, ensure_ascii=False, indent=2)
    safe_print(f"  {C.c(C.GREEN, '✓')} JSON: {C.c(C.DIM, str(json_file))}")

    patent_terms_file = output_dir / "patent_terms.parquet"
    patent_terms_csv  = output_dir / "patent_terms.csv"
    patent_rows = []
    for (application_number, title, abstract), terms in zip(all_patents, extracted_terms_list):
        verified_terms = [term for term in terms if term_verified_map.get(term, False)]
        patent_rows.append({
            'application_number': application_number,
            'title': title,
            'abstract': abstract,
            'extracted_terms': terms,
            'extracted_terms_text': ' | '.join(terms),
            'extracted_terms_count': len(terms),
            'verified_terms': verified_terms,
            'verified_terms_text': ' | '.join(verified_terms),
            'verified_terms_count': len(verified_terms),
        })

    patent_df = pd.DataFrame(patent_rows)
    patent_df.to_parquet(patent_terms_file, index=False)
    patent_df.to_csv(patent_terms_csv, index=False, encoding='utf-8-sig')
    safe_print(f"  {C.c(C.GREEN, '✓')} Patent Parquet: {C.c(C.DIM, str(patent_terms_file))}")
    safe_print(f"  {C.c(C.GREEN, '✓')} Patent CSV: {C.c(C.DIM, str(patent_terms_csv))}")

    # Excel：写入验证详情 + 统计摘要
    if opts['enable_validate'] and final_results:
        excel_writer.write_validation_sheet(final_results)
    excel_writer.write_summary_sheet(
        results_data['summary'],
        extractor.config.model,
        category_stats,
    )
    safe_print(f"  {C.c(C.GREEN, '✓')} Excel: {C.c(C.DIM, excel_writer.filepath)}")

    # 完成
    print_section_header("🎉  处理完成", 80)
    safe_print(f"\n  {C.c(C.GREEN, '✓')} 成功处理 {C.c(C.BOLD, DATASET_SIZE)} 个专利")
    if opts['enable_validate']:
        pass_pct_final = verified_count / max(validated_count, 1) * 100
        safe_print(f"  {C.c(C.GREEN, '✓')} 验证通过: "
                   f"{C.c(C.BOLD, str(verified_count))} / {validated_count}  "
                   f"{C.c(C.BOLD, f'({pass_pct_final:.1f}%)')}")
    safe_print(f"  {C.c(C.GREEN, '✓')} 总耗时: {C.c(C.BOLD, f'{total_time/60:.1f}')} 分钟")
    safe_print(f"  {C.c(C.GREEN, '✓')} 总成本: {C.c(C.YELLOW, f'RMB{estimated_cost:.3f}')}\n")

    if opts['enable_validate']:
        threshold_calc.print_statistics()


if __name__ == "__main__":
    safe_print(f"\n{C.BOLD}{'═' * 80}")
    safe_print(f"  专利术语提取与验证系统")
    safe_print(f"  Patent Term Extraction & Validation System")
    safe_print(f"{'═' * 80}{C.RESET}\n")

    asyncio.run(main())
