"""Reading Verilog source files the same way everywhere.

Windows editors (Notepad, PowerShell's Set-Content) often save UTF-8 with a byte-order
mark, and Python's default encoding there is cp1252. Icarus Verilog does not skip the
BOM ("Unknown module type"), and cp1252 garbles non-ASCII comments. So every stage reads
sources through here: UTF-8, BOM removed, undecodable bytes replaced (never a crash).
"""

from __future__ import annotations

from pathlib import Path

BOM = b"\xef\xbb\xbf"


def read_source(path: Path) -> str:
    return path.read_bytes().removeprefix(BOM).decode("utf-8", errors="replace")


def has_bom(path: Path) -> bool:
    with path.open("rb") as f:
        return f.read(3) == BOM
