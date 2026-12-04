import os
import sys
from typing import TextIO

from inventory_template_cli.models import Diagnostics, Mark, ReportLine

SYMBOLS = {Mark.CREATED: "+", Mark.MERGED: "~", Mark.UNCHANGED: "=", Mark.SKIPPED: "-", Mark.EXPORTED: "+"}
SUMMARY_ORDER = (Mark.EXPORTED, Mark.CREATED, Mark.MERGED, Mark.UNCHANGED, Mark.SKIPPED)
INDENT = "  "
SUB_INDENT = "      "

_GREEN, _YELLOW, _RED, _DIM, _BOLD, _RESET = "\033[32m", "\033[33m", "\033[31m", "\033[2m", "\033[1m", "\033[0m"
_MARK_COLORS = {Mark.CREATED: _GREEN, Mark.EXPORTED: _GREEN, Mark.MERGED: _YELLOW, Mark.UNCHANGED: _DIM,
                Mark.SKIPPED: _DIM}


class Style:
    def __init__(self, enabled: bool):
        self.enabled = enabled

    def paint(self, text: str, code: str) -> str:
        return f"{code}{text}{_RESET}" if self.enabled else text


def color_enabled(stream: TextIO) -> bool:
    if os.getenv("NO_COLOR") or not stream.isatty():
        return False
    if os.name == "nt":
        return _enable_windows_ansi()
    return True


def _enable_windows_ansi() -> bool:
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))
    except (AttributeError, OSError):
        return False


def render(diagnostics: Diagnostics, header: str, next_steps: list[str] | None = None,
           style: Style | None = None) -> str:
    style = style or Style(False)
    out = [style.paint(header, _BOLD), ""]
    if diagnostics.errors:
        out += [f"{INDENT}{style.paint('x error:', _RED)} {_indent(error, INDENT + '         ')}"
                for error in diagnostics.errors]
        out += ["", style.paint("Nothing was written.", _BOLD)]
        return "\n".join(out) + "\n"

    width = max((len(line.subject) for line in diagnostics.lines), default=0)
    for line in diagnostics.lines:
        out += _render_line(line, width, style)
    if diagnostics.warnings:
        out += ["", "Warnings:"]
        out += [_warning(warning, INDENT, style) for warning in diagnostics.warnings]
    out += ["", style.paint(_summary(diagnostics), _BOLD)]
    if next_steps:
        out += ["", "Next:"] + [f"{INDENT}{number}. {step}" for number, step in enumerate(next_steps, 1)]
    return "\n".join(out) + "\n"


def _render_line(line: ReportLine, width: int, style: Style) -> list[str]:
    symbol = style.paint(SYMBOLS[line.mark], _MARK_COLORS[line.mark])
    out = [f"{INDENT}{symbol} {line.subject:<{width}}  {line.info}".rstrip()]
    details = line.details + line.verbose_details
    out += [f"{SUB_INDENT}{label}: {', '.join(items)}" for label, items in details if items]
    out += [_warning(warning, SUB_INDENT, style) for warning in line.warnings]
    return out


def _warning(message: str, indent: str, style: Style) -> str:
    return f"{indent}{style.paint('! warning:', _YELLOW)} {_indent(message, indent + '           ')}"


def _indent(text: str, indent: str) -> str:
    return text.replace("\n", "\n" + indent)


def _summary(diagnostics: Diagnostics) -> str:
    counts = {mark: sum(1 for line in diagnostics.lines if line.mark is mark) for mark in SUMMARY_ORDER}
    parts = [f"{count} {mark}" for mark, count in counts.items() if count]
    if not parts:
        parts.append("no changes")
    if diagnostics.warning_count:
        parts.append(f"{diagnostics.warning_count} warning{'s' if diagnostics.warning_count > 1 else ''}")
    if diagnostics.from_values:
        parts.append(f"{diagnostics.from_values} from values")
    if diagnostics.to_fill:
        parts.append(f"{diagnostics.to_fill} to fill")
    return ", ".join(parts)


def print_report(text: str, failed: bool = False) -> None:
    stream = sys.stderr if failed else sys.stdout
    stream.write(text)
    stream.flush()
