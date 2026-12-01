"""Command-line interface. No logic here: parse args, call pipeline, print."""

from __future__ import annotations

import sys
from pathlib import Path

import typer
from rich.console import Console

from wavewhy import __version__, report, runner
from wavewhy.pipeline import PipelineError
from wavewhy.pipeline import diagnose as run_diagnose

app = typer.Typer(help="WaveWhy: find and explain Verilog simulation bugs.", no_args_is_help=True)


@app.command()
def diagnose(
    dut: Path = typer.Option(..., exists=True, help="Buggy design (.v)"),
    ref: Path = typer.Option(..., exists=True, help="Known-good reference design (.v)"),
    tb: Path = typer.Option(..., exists=True, help="Testbench that dumps a VCD"),
    top: str | None = typer.Option(
        None, help="Top module name (same in dut and ref). Default: auto-detect from --ref"
    ),
    clock: str | None = typer.Option(None, help="Clock signal name. Default: auto-detect"),
    edge: str | None = typer.Option(None, help="Active clock edge: pos|neg. Default: auto"),
    outputs: str = typer.Option("", help="Comma-separated output signals to compare"),
    window: int = typer.Option(8, help="Cycles of waveform context around the failure"),
    llm: str = typer.Option("none", help="none | ollama:<model> | anthropic:<model>"),
    fmt: str = typer.Option("pretty", "--format", help="pretty | md | json"),
    out: Path | None = typer.Option(None, "--out", help="Write the md/json report to a file"),
    waves: Path | None = typer.Option(
        None, "--waves", help="Keep both VCDs here, with GTKWave files that open at the failure"
    ),
    extra: list[Path] | None = typer.Option(
        None, "--extra", exists=True, help="Shared source file compiled with both (repeatable)"
    ),
) -> None:
    """Diagnose why DUT differs from the reference."""
    _utf8_output()
    # Spinner on stderr: transient, and never mixed into md/json written to stdout.
    status = Console(stderr=True).status(
        "Simulating, tracing and replaying…" + (f" then asking {llm}" if llm != "none" else "")
    )
    try:
        with status:
            result = run_diagnose(
                dut,
                ref,
                tb,
                top,
                clock,
                edge,
                [o.strip() for o in outputs.split(",") if o.strip()],
                window,
                llm,
                waves,
                extra,
            )
    except PipelineError as e:
        typer.secho(str(e), fg="red")
        raise typer.Exit(1) from e
    except NotImplementedError as e:
        typer.secho(f"Not built yet: {e}", fg="yellow")
        raise typer.Exit(2) from e

    if fmt == "pretty" and out is None:
        report.print_pretty(result)
        return
    text = report.to_json(result) if fmt == "json" else report.to_markdown(result)
    if out:
        out.write_text(text, encoding="utf-8")
        typer.echo(f"Report written to {out}")
    else:
        print(text)


DEMO = Path(__file__).parent / "demo"


@app.command()
def demo(
    llm: str = typer.Option("none", help="none | ollama:<model> | anthropic:<model>"),
    waves: Path | None = typer.Option(None, "--waves", help="Also keep the waveforms here"),
) -> None:
    """Run WaveWhy on a built-in buggy design (no files needed)."""
    _utf8_output()
    typer.secho(
        "Demo: a kettle controller (wavewhy/demo/dut.v) is compared with its reference\n"
        "(ref.v) under the same testbench (tb.v). One line of dut.v has a bug.\n",
        fg="cyan",
    )
    try:
        with Console(stderr=True).status("Simulating, tracing and replaying…"):
            result = run_diagnose(
                DEMO / "dut.v", DEMO / "ref.v", DEMO / "tb.v", llm=llm, waves=waves
            )
    except PipelineError as e:
        typer.secho(str(e), fg="red")
        raise typer.Exit(1) from e
    report.print_pretty(result)
    typer.secho(
        "\nThe planted bug: dut.v:18 compares the timer with HEAT_CYCLES instead of\n"
        "HEAT_CYCLES - 1, so the kettle heats one cycle too long (an off-by-one\n"
        "terminal count). Try it on your own design:\n"
        "  wavewhy diagnose --dut my.v --ref good.v --tb tb.v --waves waves",
        fg="cyan",
    )


def _utf8_output() -> None:
    """Redirected output on Windows defaults to the ANSI codepage, which cannot encode
    ✗/✓/… and crashed the report (`wavewhy diagnose ... > out.txt`). Write UTF-8 instead."""
    for stream in (sys.stdout, sys.stderr):
        enc = (getattr(stream, "encoding", None) or "").lower().replace("-", "")
        if enc != "utf8" and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


@app.command()
def doctor() -> None:
    """Check the required tools (Icarus) and the optional ones (GTKWave, Ollama)."""
    import shutil

    from wavewhy.llm.ollama import installed_models

    _utf8_output()
    missing = runner.check_tools()
    if missing:
        typer.secho(f"✗ Missing: {', '.join(missing)}  (see docs/SETUP.md)", fg="red")
    else:
        typer.secho("✓ iverilog and vvp found (required)", fg="green")

    if shutil.which("gtkwave"):
        typer.secho("✓ gtkwave found (optional: opens the --waves files)", fg="green")
    else:
        typer.secho("- gtkwave not found (optional: needed to open --waves files)", fg="yellow")

    models = installed_models()
    if models is None:
        typer.secho(
            "- ollama: not reachable (optional: start it for --llm ollama:<model>)", fg="yellow"
        )
    elif models:
        typer.secho(f"✓ ollama: {', '.join(models)} (optional: --llm ollama:<name>)", fg="green")
    else:
        typer.secho("- ollama: running, no models (try: ollama pull qwen2.5-coder:7b)", fg="yellow")
    if missing:
        raise typer.Exit(1)


@app.command()
def version() -> None:
    """Show version."""
    print(__version__)


if __name__ == "__main__":
    app()
