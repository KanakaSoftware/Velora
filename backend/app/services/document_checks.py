"""Syntax checks on a generated document before it is saved."""
import re

FENCE = re.compile(r"^[ \t]*```")
FENCE_LANG = re.compile(r"^[ \t]*```[ \t]*(\w*)")


def syntax_problems(text: str) -> list[str]:
    """Escaped text copied into a document: a literal \\n in a Mermaid block, or a table line ending in \\."""
    problems: list[str] = []
    fence_lang: str | None = None  # language of the open code fence; None outside fences
    for line_no, line in enumerate(text.splitlines(), start=1):
        if FENCE.match(line):
            fence_lang = FENCE_LANG.match(line).group(1).lower() if fence_lang is None else None
            continue
        if fence_lang == "mermaid" and "\\n" in line:
            problems.append(f"line {line_no}: literal \\n in a mermaid block")
        elif fence_lang is None and line.lstrip().startswith("|") and line.rstrip().endswith("\\"):
            problems.append(f"line {line_no}: table line ends in \\")
    return problems
