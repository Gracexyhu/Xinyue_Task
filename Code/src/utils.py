"""
Utility functions for patent term extraction and validation.
"""

import json
import re
from typing import List, Any, Dict


def safe_json_parse(text: str) -> Dict[str, Any]:
    # 移除一些错误
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines)

    text = text.strip()

    if not text.startswith("{"):
        start_idx = text.find("{")
        if start_idx != -1:
            text = text[start_idx:]

    if not text.endswith("}"):
        end_idx = text.rfind("}")
        if end_idx != -1:
            text = text[:end_idx + 1]

    return json.loads(text)


def clean_term(term: str, min_length: int = 2) -> str:

    if not isinstance(term, str):
        return ""

    term = term.strip()
    term = term.strip('"\'""''')
    term = term.strip(".,;:!?()[]{}，。；：！？（）【】《》")

    if len(term) < min_length:
        return ""

    if re.match(r'^[\d\s\W]+$', term):
        return ""

    return term


def filter_generic_terms(terms: List[str]) -> List[str]:

    generic_terms = {
        # 专利语言
        "本发明", "一种", "装置", "方法", "系统", "技术方案",
        "实施例", "有益效果", "优点", "特征", "目的", "背景技术",
        "具体实施方式", "附图说明", "权利要求",

        # Generic
        "方法", "系统", "装置", "设备", "技术", "过程", "步骤",
        "部分", "部件", "组件", "单元", "模块", "结构",
        "方式", "方案", "措施", "手段", "途径",

        # 形容词
        "新型", "高效", "先进", "优化", "改进", "创新",
        "重要", "关键", "主要", "核心", "显著", "明显",
        "有效", "可靠", "稳定", "精确", "准确",

        # 动词
        "提供", "包括", "具有", "能够", "可以", "实现", "达到",
        "设置", "连接", "配置", "安装", "固定", "使用", "应用",

        # Generic 英语
        "method", "system", "device", "apparatus", "technique",
        "process", "step", "part", "component", "unit", "module",
    }

    # 过滤
    filtered = []
    for term in terms:
        # 跳过
        if not term:
            continue

        if term.lower() in generic_terms:
            continue

        if len(term) < 2:
            continue

        if len(set(term)) == 1:
            continue

        filtered.append(term)

    return filtered
