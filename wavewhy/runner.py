"""Stage 1: compile + simulate the DUT and the reference with Icarus Verilog.

MVP Week 1. See docs/ARCHITECTURE.md section 3.2.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from wavewhy.models import SimResult
from wavewhy.source import has_bom, read_source

DEFAULT_TIMEOUT_S = 30


def check_tools() -> list[str]:
    """Return a list of missing required external tools."""
    return [tool for tool in ("iverilog", "vvp") if shutil.which(tool) is None]


def simulate(
    design: Path, tb: Path, timeout_s: int = DEFAULT_TIMEOUT_S, extra: tuple[Path, ...] = ()
) -> SimResult:
    """Compile `tb + design` with iverilog, run with vvp, return the VCD path.

    If the testbench has no $dumpvars, a generated dump module is compiled alongside it.
    `extra` files (shared submodules, packages) are compiled in after the design.
    Runs in a fresh temp directory so the user's folder is never touched.
    """
    workdir = Path(tempfile.mkdtemp(prefix="wavewhy_"))
    sim_bin = workdir / "sim"

    sources, includes = [], []
    for i, src in enumerate((tb.resolve(), design.resolve(), *(e.resolve() for e in extra))):
        if has_bom(src):
            # Icarus chokes on a UTF-8 byte-order mark; compile a BOM-free copy instead,
            # keeping the original folder on the include path for `include files.
            clean = workdir / f"src{i}_{src.name}"
            clean.write_text(read_source(src), encoding="utf-8")
            includes.append(f"-I{src.parent}")  # no space after -I
            sources.append(str(clean))
        else:
            sources.append(str(src))
    if not _DUMPVARS.search(_COMMENTS.sub("", read_source(tb))):
        sources.append(str(_dump_module(tb, workdir)))
    # Options must come before the first file: iverilog stops parsing options there.
    compile_cmd = ["iverilog", "-g2012", *includes, "-o", str(sim_bin), *sources]
    comp = subprocess.run(compile_cmd, check=False, capture_output=True, text=True, cwd=workdir)
    if comp.returncode != 0:
        shutil.rmtree(workdir, ignore_errors=True)
        return SimResult(ok=False, vcd_path=None, compile_errors=comp.stderr or comp.stdout)

    try:
        run = subprocess.run(
            ["vvp", "-n", str(sim_bin)],
            check=False,
            capture_output=True,
            text=True,
            cwd=workdir,
            timeout=timeout_s,
        )
    except subprocess.TimeoutExpired:
        shutil.rmtree(workdir, ignore_errors=True)
        return SimResult(ok=False, vcd_path=None, timed_out=True)

    vcds = list(workdir.glob("*.vcd"))
    vcd = vcds[0] if vcds else None
    if vcd is None:
        shutil.rmtree(workdir, ignore_errors=True)
    return SimResult(ok=vcd is not None, vcd_path=vcd, stdout=run.stdout, stderr=run.stderr)


_COMMENTS = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)
_DUMPVARS = re.compile(r"\$dumpvars\b")


def _dump_module(tb: Path, workdir: Path) -> Path:
    """A module that dumps every testbench top. Icarus elaborates each module nothing
    instantiates as its own root, so this runs alongside the testbench without edits."""
    from wavewhy.detect import top_candidates  # pyslang import only when needed

    tops = top_candidates(tb) or ["tb"]
    path = workdir / "wavewhy_dump.v"
    path.write_text(
        "module wavewhy_dump;\n"
        f'  initial begin $dumpfile("wave.vcd"); $dumpvars(0, {", ".join(tops)}); end\n'
        "endmodule\n",
        encoding="utf-8",
    )
    return path
