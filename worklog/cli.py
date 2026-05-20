import sys
from pathlib import Path
from typing import Annotated, Optional

import pandas as pd
import typer
from rich.console import Console

from .aggregator import build_dataframe
from .parser import parse_file

app = typer.Typer(help="Parse and summarize Obsidian-style work logs.")
_err = Console(stderr=True)

_EXT_TO_FORMAT = {
    ".csv": "csv",
    ".tsv": "tsv",
    ".md": "markdown",
    ".xlsx": "xlsx",
}


def _render(df: pd.DataFrame, fmt: str) -> str:
    if fmt in ("markdown", "md"):
        return df.to_markdown(index=False)
    if fmt == "csv":
        return df.to_csv(index=False)
    if fmt == "tsv":
        return df.to_csv(index=False, sep="\t")
    raise ValueError(f"Unknown format: {fmt!r}")


def _save(df: pd.DataFrame, path: Path) -> None:
    fmt = _EXT_TO_FORMAT.get(path.suffix.lower())
    if fmt is None:
        raise typer.BadParameter(
            f"Unsupported extension {path.suffix!r}. Use .csv, .tsv, .md, or .xlsx."
        )
    if fmt == "xlsx":
        df.to_excel(path, index=False)
    else:
        path.write_text(_render(df, fmt), encoding="utf-8")


@app.command()
def main(
    files: Annotated[list[Path], typer.Argument(help="Work log Markdown file(s)")],
    config: Annotated[
        Path, typer.Option("--config", "-c", help="Config file (TOML/JSON/YAML)")
    ] = Path.home() / ".config/worklog.toml",
    fmt: Annotated[
        str, typer.Option("--format", "-f", help="Stdout format: markdown, csv, tsv")
    ] = "markdown",
    output: Annotated[
        Optional[Path], typer.Option("--output", "-o", help="Output file (.csv/.tsv/.md/.xlsx)")
    ] = None,
) -> None:
    from confuk import parse_config
    from omegaconf import OmegaConf

    cfg = parse_config(Path(config), "omegaconf")

    projects_raw = OmegaConf.select(cfg, "schema.projects", default=None)
    projects: list[str] | None = list(projects_raw) if projects_raw is not None else None
    default_project: str | None = OmegaConf.select(cfg, "schema.default_project", default=None)
    time_unit: str = OmegaConf.select(cfg, "schema.time_unit", default="hours")
    fill_dates: bool = OmegaConf.select(cfg, "schema.fill_dates", default=False)
    work_log_heading: str = OmegaConf.select(cfg, "parser.work_log_heading", default="Work Log")

    days = []
    for f in files:
        if not f.exists():
            _err.print(f"[red]File not found:[/red] {f}")
            raise typer.Exit(1)
        days.extend(
            parse_file(f, work_log_heading=work_log_heading, default_project=default_project)
        )

    days.sort(key=lambda d: d.date)

    if not days:
        _err.print("[yellow]No work log entries found.[/yellow]")
        raise typer.Exit(0)

    df = build_dataframe(days, projects, time_unit, fill_dates=fill_dates)

    if output:
        _save(df, output)
        Console().print(f"[green]Saved to {output}[/green]")
    else:
        try:
            print(_render(df, fmt))
        except ValueError as e:
            _err.print(f"[red]{e}[/red]")
            raise typer.Exit(1)
