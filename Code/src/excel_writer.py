"""
Excel 报告输出
"""

from pathlib import Path
from datetime import datetime
from typing import List, Dict, Tuple, Optional
import logging

logger = logging.getLogger(__name__)

try:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False

# ── 颜色主题 ──────────────────────────────────────────────────────────────────
_NAVY     = "1F4E79"
_MID_BLUE = "2E75B6"
_WHITE    = "FFFFFF"
_ROW_EVEN = "EAF3FB"
_ROW_ODD  = "FFFFFF"
_VERIFIED = "E8F5E9"
_UNVERIF  = "FFEBEE"
_PENDING  = "FFFDE7"


def _fill(hex_color: str) -> "PatternFill":
    return PatternFill("solid", fgColor=hex_color)


def _thin_border() -> "Border":
    s = Side(style="thin", color="D0D0D0")
    return Border(left=s, right=s, top=s, bottom=s)


def _style_cell(cell, row_parity: int, wrap: bool = False,
                center: bool = False, fill_override: Optional[str] = None,
                bold: bool = False, font_size: int = 10):
    fc = fill_override or (_ROW_EVEN if row_parity % 2 == 0 else _ROW_ODD)
    cell.fill = _fill(fc)
    cell.border = _thin_border()
    cell.alignment = Alignment(
        vertical="center",
        horizontal="center" if center else "left",
        wrap_text=wrap,
    )
    cell.font = Font(name="微软雅黑", size=font_size, bold=bold)


def _header_row(ws, headers: List[Tuple[str, int]], row: int = 1):
    """写表头行"""
    ws.row_dimensions[row].height = 28
    for col, (text, width) in enumerate(headers, 1):
        cell = ws.cell(row=row, column=col, value=text)
        cell.font = Font(bold=True, color=_WHITE, name="微软雅黑", size=10)
        cell.fill = _fill(_NAVY)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = _thin_border()
        ws.column_dimensions[get_column_letter(col)].width = width


class ExcelReportWriter:
    """
    流式 Excel报告生成
    """

    def __init__(self, filepath: str, enable_validation: bool = True):
        if not OPENPYXL_AVAILABLE:
            raise ImportError("请安装 openpyxl：pip install openpyxl")

        self.filepath = filepath
        self.enable_validation = enable_validation

        self._wb = Workbook()
        self._wb.remove(self._wb.active)

        # Sheet 1：专利提取结果，流式写入
        self._ws_pat = self._wb.create_sheet("专利提取结果")
        self._pat_row = 2
        self._write_patent_header()

        # 立即落盘，我们可以在提取中途打开
        self._wb.save(filepath)

    # 专利 Sheet

    def _write_patent_header(self):
        headers = [
            ("序号", 7), ("申请号", 22), ("标题", 46), ("摘要原文", 62),
            ("提取术语数", 11), ("提取术语（| 分隔）", 62),
        ]
        if self.enable_validation:
            headers += [("验证通过数", 11), ("验证通过术语（| 分隔）", 62)]
        _header_row(self._ws_pat, headers)
        ncols = len(headers)
        self._ws_pat.freeze_panes = "A2"
        self._ws_pat.auto_filter.ref = f"A1:{get_column_letter(ncols)}1"

    def append_patents(
        self,
        patents: List[Tuple[str, str, str]],
        terms_list: List[List[str]],
        global_start_idx: int,
    ):
        """追加一批专利行"""
        ws = self._ws_pat
        for i, ((app_num, title, abstract), terms) in enumerate(zip(patents, terms_list)):
            row = self._pat_row
            seq = global_start_idx + i + 1
            terms_str = " | ".join(terms) if terms else ""
            vals = [seq, app_num, title, abstract, len(terms), terms_str]
            if self.enable_validation:
                vals += ["", ""]

            for col, val in enumerate(vals, 1):
                cell = ws.cell(row=row, column=col, value=val)
                _style_cell(
                    cell, seq,
                    wrap=(col in (3, 4, 6, 8)),
                    center=(col in (1, 5, 7)),
                )
            ws.row_dimensions[row].height = 38 if len(terms_str) > 80 else 18
            self._pat_row += 1

        self._wb.save(self.filepath)

    def update_validation_columns(
        self,
        extracted_terms_list: List[List[str]],
        term_verified_map: Dict[str, bool],
    ):
        """验证完成后，回填专利 Sheet 的第7、8列"""
        if not self.enable_validation:
            return
        ws = self._ws_pat
        for row_offset, terms in enumerate(extracted_terms_list):
            row = 2 + row_offset
            verified = [t for t in terms if term_verified_map.get(t, False)]
            fc = _VERIFIED if verified else _PENDING

            c7 = ws.cell(row=row, column=7, value=len(verified))
            c8 = ws.cell(row=row, column=8,
                         value=" | ".join(verified) if verified else "")
            _style_cell(c7, row_offset, center=True, fill_override=fc)
            _style_cell(c8, row_offset, wrap=True,  fill_override=fc)
            ws.row_dimensions[row].height = (
                38 if len(" | ".join(verified)) > 80 else 18
            )
        self._wb.save(self.filepath)

    # 术语验证详情 Sheet

    def write_validation_sheet(self, final_results: List[Dict]):
        """写术语验证详情 Sheet（全量术语，含置信度/来源/理由）"""
        ws = self._wb.create_sheet("术语验证详情")
        headers = [
            ("术语", 22), ("验证通过", 11), ("置信度", 10),
            ("验证来源", 14), ("类别", 18), ("子类别", 18),
            ("技术层级", 12), ("判断理由", 54),
        ]
        _header_row(ws, headers)
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}1"

        for row_idx, r in enumerate(final_results, 2):
            verified = r.get("is_verified", False)
            fc = _VERIFIED if verified else _UNVERIF
            row_data = [
                r.get("term", ""),
                "✓ 通过" if verified else "✗ 未通过",
                round(r.get("confidence", 0.0), 3),
                r.get("verification_sources", ""),
                r.get("category", ""),
                r.get("subcategory", ""),
                r.get("technical_level", ""),
                r.get("reason", ""),
            ]
            for col, val in enumerate(row_data, 1):
                cell = ws.cell(row=row_idx, column=col, value=val)
                _style_cell(
                    cell, row_idx,
                    wrap=(col == 8),
                    center=(col in (2, 3)),
                    fill_override=fc,
                )
            ws.row_dimensions[row_idx].height = 18

        self._wb.save(self.filepath)

    # 统计摘要 Sheet

    def write_summary_sheet(
        self,
        summary: Dict,
        model_name: str,
        category_stats: Dict,
    ):
        """写统计摘要 Sheet（核心指标 + Top类别分布）"""
        ws = self._wb.create_sheet("统计摘要")
        ws.column_dimensions["A"].width = 26
        ws.column_dimensions["B"].width = 20
        ws.column_dimensions["C"].width = 32

        # 大标题
        tc = ws.cell(row=1, column=1, value="专利术语提取与验证 — 统计摘要")
        tc.font = Font(bold=True, name="微软雅黑", size=14, color=_MID_BLUE)
        ws.merge_cells("A1:C1")
        ws.row_dimensions[1].height = 38

        # 元信息
        for r, txt in [(2, f"模型：{model_name}"),
                       (3, f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")]:
            cell = ws.cell(row=r, column=1, value=txt)
            cell.font = Font(name="微软雅黑", size=10, italic=True, color="555555")
        ws.row_dimensions[4].height = 10

        # 核心指标
        _header_row(ws, [("指标", 26), ("数值", 20), ("备注", 32)], row=5)
        ws.row_dimensions[5].height = 26

        verified_terms = summary.get("verified_terms", None)
        unique_terms   = summary.get("unique_terms", 1)
        verif_rate = (
            f"{verified_terms / unique_terms * 100:.1f}%"
            if verified_terms is not None else "—（未开启验证）"
        )
        metrics = [
            ("处理专利数",   summary.get("dataset_size", 0),              ""),
            ("提取术语总数", summary.get("total_terms", 0),               "含重复"),
            ("唯一术语数",   unique_terms,                                 "去重后"),
            ("验证通过数",   verified_terms if verified_terms is not None else "—", ""),
            ("验证率",       verif_rate,                                   ""),
            ("平均置信度",   f"{summary.get('avg_confidence', 0):.3f}",   "0–1"),
            ("总耗时",       f"{summary.get('total_time', 0)/60:.1f} 分钟", ""),
            ("预估成本",     f"RMB {summary.get('estimated_cost_cny', 0):.3f}", "仅提取阶段"),
        ]
        for i, (metric, value, note) in enumerate(metrics):
            row = 6 + i
            fc = _ROW_EVEN if i % 2 == 0 else _ROW_ODD
            for col, val in enumerate([metric, value, note], 1):
                _style_cell(ws.cell(row=row, column=col, value=val), i, fill_override=fc)
            ws.row_dimensions[row].height = 20

        # Top 分类分布
        if category_stats:
            start_r = 6 + len(metrics) + 2
            title_cell = ws.cell(row=start_r - 1, column=1, value="Top 技术类别分布")
            title_cell.font = Font(bold=True, name="微软雅黑", size=11, color=_NAVY)
            _header_row(ws, [("类别", 26), ("术语数", 20), ("占比", 32)], row=start_r)
            total_cat = sum(category_stats.values()) or 1
            sorted_cats = sorted(category_stats.items(), key=lambda x: -x[1])[:15]
            for j, (cat, cnt) in enumerate(sorted_cats):
                row = start_r + 1 + j
                pct = f"{cnt / total_cat * 100:.1f}%"
                fc = _ROW_EVEN if j % 2 == 0 else _ROW_ODD
                for col, val in enumerate([cat, cnt, pct], 1):
                    _style_cell(
                        ws.cell(row=row, column=col, value=val), j, fill_override=fc
                    )
                ws.row_dimensions[row].height = 18

        self._wb.save(self.filepath)
