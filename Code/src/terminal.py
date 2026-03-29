"""
终端输出美化
ANSI颜色、对齐布局、CJK宽度计算
"""

import os
import threading

# ANSI颜色映射
_COLOR_MAP = {
    "RESET":   "\033[0m",
    "BOLD":    "\033[1m",
    "DIM":     "\033[2m",
    "CYAN":    "\033[38;5;116m",
    "GREEN":   "\033[38;5;114m",
    "YELLOW":  "\033[38;5;222m",
    "MAGENTA": "\033[38;5;175m",
    "WHITE":   "\033[97m",
    "GRAY":    "\033[90m",
    "ORANGE":  "\033[38;5;209m",
    "RED":     "\033[38;5;203m",
    "BLUE":    "\033[38;5;75m",
}


class C:
    """终端ANSI颜色常量"""
    _on = (os.name != "nt") or ("WT_SESSION" in os.environ) or ("ANSICON" in os.environ)

    RESET   = _COLOR_MAP["RESET"]   if _on else ""
    BOLD    = _COLOR_MAP["BOLD"]    if _on else ""
    DIM     = _COLOR_MAP["DIM"]     if _on else ""
    CYAN    = _COLOR_MAP["CYAN"]    if _on else ""
    GREEN   = _COLOR_MAP["GREEN"]   if _on else ""
    YELLOW  = _COLOR_MAP["YELLOW"]  if _on else ""
    MAGENTA = _COLOR_MAP["MAGENTA"] if _on else ""
    WHITE   = _COLOR_MAP["WHITE"]   if _on else ""
    GRAY    = _COLOR_MAP["GRAY"]    if _on else ""
    ORANGE  = _COLOR_MAP["ORANGE"]  if _on else ""
    RED     = _COLOR_MAP["RED"]     if _on else ""
    BLUE    = _COLOR_MAP["BLUE"]    if _on else ""

    @classmethod
    def enable_windows(cls):
        """在Windows控制台上启用ANSI转义序列支持"""
        if os.name == "nt":
            try:
                import ctypes
                kernel32 = ctypes.windll.kernel32
                handle = kernel32.GetStdHandle(-11)
                mode = ctypes.c_ulong()
                kernel32.GetConsoleMode(handle, ctypes.byref(mode))
                kernel32.SetConsoleMode(handle, mode.value | 0x0004)
                cls._on = True
                for name, code in _COLOR_MAP.items():
                    setattr(cls, name, code)
            except Exception:
                pass

    @staticmethod
    def c(color: str, text) -> str:
        """包裹文本为指定颜色"""
        return f"{color}{text}{C.RESET}" if color else str(text)


# 初始化颜色
C.enable_windows()

# 线程打印
_PRINT_LOCK = threading.Lock()


def safe_print(*args, **kwargs):
    """线程安全的 print，防止多线程输出交叉"""
    kwargs.setdefault("flush", True)
    with _PRINT_LOCK:
        print(*args, **kwargs)


def cjk_width(s: str) -> int:
    """计算字符串的终端显示宽度"""
    return sum(2 if ord(ch) > 0x2E7F else 1 for ch in s)


def aligned_row(label: str, value: str, col: int = 11) -> str:
    """生成对齐的配置行，label右填充至col显示列宽"""
    pad = max(1, col - cjk_width(label))
    return label + " " * pad + value


def print_section_header(title: str, width: int = 80):
    """章节标题"""
    safe_print(f"\n{C.BOLD}{'═' * width}")
    safe_print(f"{title}")
    safe_print(f"{'═' * width}{C.RESET}")


def print_subsection(title: str, width: int = 80):
    """子章节标题"""
    safe_print(f"\n{C.c(C.CYAN, title)}")
    safe_print(f"{C.c(C.DIM, '─' * width)}")
