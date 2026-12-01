"""Guess --top and --clock/--edge from the reference source, so they are optional.

Top module: the module defined in the reference that no other module there instantiates
(the testbench lives in its own file, so it is not a candidate).

Clock: the signal used most often in `@(posedge X)` / `@(negedge X)` event controls.
An async reset also appears there (`posedge clk or posedge rst`), but only alongside the
clock, so the clock always wins on count; a tie prefers a name containing "clk"/"clock".
The edge is the one the clock is used with most.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from pyslang.syntax import SyntaxKind, SyntaxTree

from wavewhy.source import read_source
from wavewhy.tracer import _children_of_kind, _module_name

_COMMENTS = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)
_EVENT = re.compile(r"\b(posedge|negedge)\s+([A-Za-z_]\w*)")


def top_candidates(ref: Path) -> list[str]:
    """Modules in `ref` that are not instantiated by another module in `ref`."""
    tree = SyntaxTree.fromText(read_source(ref), str(ref))
    modules = [
        m
        for m in (
            _module_name(mod) for mod in _children_of_kind(tree.root, SyntaxKind.ModuleDeclaration)
        )
        if m
    ]
    used = {
        str(inst).split()[0]
        for inst in _children_of_kind(tree.root, SyntaxKind.HierarchyInstantiation)
    }
    return [m for m in modules if m not in used]


def find_top(ref: Path) -> str:
    """The single top module of the reference; ValueError if there isn't exactly one."""
    tops = top_candidates(ref)
    if len(tops) == 1:
        return tops[0]
    if not tops:
        raise ValueError(f"No module found in {ref.name}. Pass --top.")
    raise ValueError(f"Several top-level modules in {ref.name} ({', '.join(tops)}). Pass --top.")


def find_clock(ref: Path) -> tuple[str, str] | None:
    """(clock name, 'pos'|'neg') from the event controls in `ref`, or None if there are none."""
    text = _COMMENTS.sub("", read_source(ref))
    uses = _EVENT.findall(text)
    if not uses:
        return None
    count = Counter(name for _, name in uses)
    clock = max(count, key=lambda n: (count[n], "clk" in n.lower() or "clock" in n.lower()))
    edges = Counter(edge for edge, name in uses if name == clock)
    return clock, "neg" if edges["negedge"] > edges["posedge"] else "pos"
