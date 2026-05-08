#!/usr/bin/env python3
"""
pdftools - A CLI for PDF manipulation (merge, reorder, delete pages)
Inspired by ilovepdf.com
"""

from __future__ import annotations

import platform
import re
import subprocess
import sys
from pathlib import Path
from typing import Annotated, Optional

import typer
from pypdf import PdfReader, PdfWriter
from rich import print as rprint
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table
from rich.text import Text

app = typer.Typer(
    name="pdftools",
    help="[bold cyan]pdftools[/] — Manipulate your PDFs from the command line 🗂️\n\n[dim]Use [bold]pdftools <command> --help[/] to display detailed documentation for each command.[/]",
    rich_markup_mode="rich",
    no_args_is_help=True,
    add_completion=False,
)

console = Console()


# ─────────────────────────── helpers ────────────────────────────


def _resolve(path: Path) -> Path:
    p = path.expanduser().resolve()
    if not p.exists():
        rprint(f"[red]✗ File not found:[/] {p}")
        raise typer.Exit(1)
    if p.suffix.lower() != ".pdf":
        rprint(f"[red]✗ Not a PDF file:[/] {p}")
        raise typer.Exit(1)
    return p


def _output_path(output: Optional[Path], default_name: str) -> Path:
    if output:
        p = output.expanduser().resolve()
        p.parent.mkdir(parents=True, exist_ok=True)
        return p
    return Path.cwd() / default_name


def _page_count(pdf_path: Path) -> int:
    return len(PdfReader(str(pdf_path)).pages)


def _parse_page_ranges(spec: str, total: int) -> list[int]:
    # Parses a human-readable page spec into a list of 0-based indices.
    # Valid examples: '1', '1-3', '1,3,5-7', 'all'
    if spec.strip().lower() == "all":
        return list(range(total))

    indices: list[int] = []
    parts = re.split(r"[,\s]+", spec.strip())
    for part in parts:
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            bounds = part.split("-", 1)
            try:
                start, end = int(bounds[0]), int(bounds[1])
            except ValueError:
                rprint(f"[red]✗ Invalid range:[/] '{part}'")
                raise typer.Exit(1)
            if start < 1 or end > total or start > end:
                rprint(
                    f"[red]✗ Range out of bounds:[/] '{part}' "
                    f"(PDF has {total} pages)"
                )
                raise typer.Exit(1)
            indices.extend(range(start - 1, end))
        else:
            try:
                n = int(part)
            except ValueError:
                rprint(f"[red]✗ Invalid page number:[/] '{part}'")
                raise typer.Exit(1)
            if n < 1 or n > total:
                rprint(
                    f"[red]✗ Page out of bounds:[/] {n} "
                    f"(PDF has {total} pages)"
                )
                raise typer.Exit(1)
            indices.append(n - 1)
    return indices


def _success(msg: str) -> None:
    rprint(f"[bold green]✓[/] {msg}")


def _check_overwrite(path: Path) -> None:
    if path.exists():
        typer.confirm(f"'{path.name}' already exists. Overwrite?", abort=True)


def _info_table(rows: list[tuple[str, str]], title: str) -> None:
    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column(style="dim")
    table.add_column(style="bold white")
    for label, value in rows:
        table.add_row(label, value)
    console.print(Panel(table, title=f"[cyan]{title}[/]", expand=False))


_README = Path(__file__).parent / "README.md"


def _readme_section(command: str) -> str:
    if not _README.exists():
        return "No documentation found in README.md."
    text = _README.read_text(encoding="utf-8")
    match = re.search(rf"(### `{re.escape(command)}`.*?)(?=\n### |\Z)", text, re.DOTALL)
    if not match:
        return f"No section `### `{command}`` found in README."
    return match.group(1).strip()


def _make_help_cb(command: str):
    def cb(value: bool) -> None:
        if value:
            console.print(Markdown(_readme_section(command)))
            raise typer.Exit()
    return cb


# ──────────────────────────── info ──────────────────────────────


@app.command("info", context_settings={"help_option_names": []})
def info_cmd(
    file: Annotated[Path, typer.Argument(help="PDF file to inspect", metavar="FILE")],
    _help: Annotated[bool, typer.Option("--help", "-h", is_eager=True, callback=_make_help_cb("info"))] = False,
):
    """
    [bold]Display information[/] about a PDF (pages, metadata).
    """
    path = _resolve(file)
    reader = PdfReader(str(path))
    meta = reader.metadata or {}
    n = len(reader.pages)

    rows = [
        ("File", str(path.name)),
        ("Pages", str(n)),
        ("Title", str(meta.get("/Title", "—"))),
        ("Author", str(meta.get("/Author", "—"))),
        ("Creator", str(meta.get("/Creator", "—"))),
        ("Producer", str(meta.get("/Producer", "—"))),
        ("Encrypted", "Yes" if reader.is_encrypted else "No"),
    ]
    _info_table(rows, path.name)


# ──────────────────────────── merge ─────────────────────────────


@app.command("merge", context_settings={"help_option_names": []})
def merge_cmd(
    files: Annotated[list[Path], typer.Argument(help="PDFs to merge in order", metavar="FILE...")],
    output: Annotated[
        Optional[Path],
        typer.Option("-o", "--output", help="Output file", metavar="OUTPUT"),
    ] = None,
    _help: Annotated[bool, typer.Option("--help", "-h", is_eager=True, callback=_make_help_cb("merge"))] = False,
):
    """
    [bold]Merge multiple PDFs[/] into one, in the given order.

    [dim]Examples:
      pdftools merge a.pdf b.pdf c.pdf
      pdftools merge a.pdf b.pdf -o result.pdf[/]
    """
    if len(files) < 2:
        rprint("[red]✗ Provide at least two PDF files to merge.[/]")
        raise typer.Exit(1)

    paths = [_resolve(f) for f in files]
    out = _output_path(output, "merged.pdf")
    _check_overwrite(out)

    writer = PdfWriter()
    total_pages = 0

    with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"), console=console) as prog:
        task = prog.add_task("Merging…", total=len(paths))
        for p in paths:
            reader = PdfReader(str(p))
            n = len(reader.pages)
            for page in reader.pages:
                writer.add_page(page)
            total_pages += n
            prog.advance(task)
            prog.console.print(f"  [dim]+ {p.name}[/] [green]({n} page{'s' if n > 1 else ''})[/]")

    with open(out, "wb") as f:
        writer.write(f)

    _success(
        f"Merged [bold]{len(paths)} files[/] → [cyan]{out.name}[/]  "
        f"([bold]{total_pages}[/] pages total)"
    )


# ─────────────────────────── reorder ────────────────────────────


@app.command("reorder", context_settings={"help_option_names": []})
def reorder_cmd(
    file: Annotated[Path, typer.Argument(help="Source PDF file", metavar="FILE")],
    pages: Annotated[
        str,
        typer.Argument(
            help="Consecutive pages to move (e.g. '3', '2-4'). With --strict: full page order (e.g. '3,1,2').",
            metavar="PAGES",
        ),
    ],
    to: Annotated[
        Optional[int],
        typer.Option("--to", "-t", help="Target position for the first moved page (1-based). Required without --strict."),
    ] = None,
    strict: Annotated[
        bool,
        typer.Option("--strict", help="Specify the exact order of all pages in the PDF."),
    ] = False,
    output: Annotated[
        Optional[Path],
        typer.Option("-o", "--output", help="Output file", metavar="OUTPUT"),
    ] = None,
    _help: Annotated[bool, typer.Option("--help", "-h", is_eager=True, callback=_make_help_cb("reorder"))] = False,
):
    """
    [bold]Move a block of pages[/] to a target position in the PDF.
    With [bold]--strict[/], specify the exact order of all pages.

    [dim]Examples (move):
      pdftools reorder doc.pdf 3 --to 1
      pdftools reorder doc.pdf 2-4 --to 6 -o reordered.pdf

    Examples (strict):
      pdftools reorder doc.pdf 3,1,2 --strict
      pdftools reorder doc.pdf "2-4,1" --strict -o reordered.pdf[/]
    """
    path = _resolve(file)
    total = _page_count(path)
    out = _output_path(output, f"{path.stem}_reordered.pdf")
    _check_overwrite(out)

    if strict:
        if to is not None:
            rprint("[red]✗ --to and --strict are mutually exclusive.[/]")
            raise typer.Exit(1)
        indices = _parse_page_ranges(pages, total)
    else:
        if to is None:
            rprint("[red]✗ Specify a target position with [bold]--to POSITION[/] (or use --strict).[/]")
            raise typer.Exit(1)
        if to < 0:
            to = total + to + 1
        if to < 1 or to > total:
            rprint(f"[red]✗ Target position out of bounds: {to} (PDF has {total} pages)[/]")
            raise typer.Exit(1)

        move_indices = sorted(_parse_page_ranges(pages, total))
        for i in range(len(move_indices) - 1):
            if move_indices[i + 1] != move_indices[i] + 1:
                rprint("[red]✗ Pages to move must be consecutive.[/]")
                raise typer.Exit(1)

        move_set = set(move_indices)
        remaining = [i for i in range(total) if i not in move_set]
        insert_pos = min(to - 1, len(remaining))
        indices = remaining[:insert_pos] + move_indices + remaining[insert_pos:]

    reader = PdfReader(str(path))
    writer = PdfWriter()
    for idx in indices:
        writer.add_page(reader.pages[idx])

    with open(out, "wb") as f:
        writer.write(f)

    if strict:
        order_display = " → ".join(str(i + 1) for i in indices)
        _success(
            f"Reordered: [dim]{order_display}[/] → [cyan]{out.name}[/] "
            f"([bold]{len(indices)}[/] pages)"
        )
    else:
        moved_display = ", ".join(str(i + 1) for i in move_indices)
        _success(
            f"Moved page{'s' if len(move_indices) > 1 else ''} "
            f"[bold]{moved_display}[/] → position [bold]{to}[/] "
            f"→ [cyan]{out.name}[/]"
        )


# ──────────────────────────── delete ────────────────────────────


@app.command("delete", context_settings={"help_option_names": []})
def delete_cmd(
    file: Annotated[Path, typer.Argument(help="Source PDF file", metavar="FILE")],
    pages: Annotated[
        str,
        typer.Argument(
            help="Pages to delete. E.g. '2', '1,3', '5-8'",
            metavar="PAGES",
        ),
    ],
    output: Annotated[
        Optional[Path],
        typer.Option("-o", "--output", help="Output file", metavar="OUTPUT"),
    ] = None,
    _help: Annotated[bool, typer.Option("--help", "-h", is_eager=True, callback=_make_help_cb("delete"))] = False,
):
    """
    [bold]Delete pages[/] from a PDF.

    [dim]Examples:
      pdftools delete doc.pdf 1
      pdftools delete doc.pdf "2,4,6"
      pdftools delete doc.pdf 5-10 -o trimmed.pdf[/]
    """
    path = _resolve(file)
    total = _page_count(path)
    to_delete = set(_parse_page_ranges(pages, total))
    kept = [i for i in range(total) if i not in to_delete]
    out = _output_path(output, f"{path.stem}_deleted.pdf")
    _check_overwrite(out)

    if not kept:
        rprint("[red]✗ Cannot delete all pages from the PDF.[/]")
        raise typer.Exit(1)

    reader = PdfReader(str(path))
    writer = PdfWriter()
    for idx in kept:
        writer.add_page(reader.pages[idx])

    with open(out, "wb") as f:
        writer.write(f)

    deleted_nums = sorted(i + 1 for i in to_delete)
    _success(
        f"Deleted page{'s' if len(deleted_nums) > 1 else ''} "
        f"[red]{', '.join(map(str, deleted_nums))}[/] → "
        f"[cyan]{out.name}[/] ([bold]{len(kept)}[/] pages remaining)"
    )


# ──────────────────────────── extract ───────────────────────────


@app.command("extract", context_settings={"help_option_names": []})
def extract_cmd(
    file: Annotated[Path, typer.Argument(help="Source PDF file", metavar="FILE")],
    pages: Annotated[
        str,
        typer.Argument(
            help="Pages to extract. E.g. '1-3', '1,4,7', 'all'",
            metavar="PAGES",
        ),
    ],
    output: Annotated[
        Optional[Path],
        typer.Option("-o", "--output", help="Output file", metavar="OUTPUT"),
    ] = None,
    _help: Annotated[bool, typer.Option("--help", "-h", is_eager=True, callback=_make_help_cb("extract"))] = False,
):
    """
    [bold]Extract pages[/] from a PDF into a new file.

    [dim]Examples:
      pdftools extract report.pdf 1-5
      pdftools extract report.pdf "1,3,7-9" -o extracted.pdf[/]
    """
    path = _resolve(file)
    total = _page_count(path)
    indices = _parse_page_ranges(pages, total)
    out = _output_path(output, f"{path.stem}_extracted.pdf")
    _check_overwrite(out)

    reader = PdfReader(str(path))
    writer = PdfWriter()
    for idx in indices:
        writer.add_page(reader.pages[idx])

    with open(out, "wb") as f:
        writer.write(f)

    _success(
        f"Extracted [bold]{len(indices)}[/] page{'s' if len(indices) > 1 else ''} → "
        f"[cyan]{out.name}[/]"
    )


# ──────────────────────────── split ─────────────────────────────


@app.command("split", context_settings={"help_option_names": []})
def split_cmd(
    file: Annotated[Path, typer.Argument(help="Source PDF file", metavar="FILE")],
    output_dir: Annotated[
        Optional[Path],
        typer.Option("-o", "--output-dir", help="Output directory", metavar="DIR"),
    ] = None,
    every: Annotated[
        int,
        typer.Option("--every", "-n", help="Split every N pages (default: 1 = one page per file)", min=1),
    ] = 1,
    _help: Annotated[bool, typer.Option("--help", "-h", is_eager=True, callback=_make_help_cb("split"))] = False,
):
    """
    [bold]Split a PDF[/] into multiple files (one page per file, or by group).

    [dim]Examples:
      pdftools split report.pdf
      pdftools split report.pdf -o ./pages/
      pdftools split report.pdf --every 3[/]
    """
    path = _resolve(file)
    total = _page_count(path)
    out_dir = (output_dir or Path.cwd() / f"{path.stem}_split").expanduser().resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        typer.confirm(f"'{out_dir.name}' already exists and is not empty. Continue?", abort=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    reader = PdfReader(str(path))
    created = 0
    padding = len(str(total))

    with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"), console=console) as prog:
        task = prog.add_task(f"Splitting (groups of {every})…", total=total)
        i = 0
        while i < total:
            chunk = range(i, min(i + every, total))
            writer = PdfWriter()
            for idx in chunk:
                writer.add_page(reader.pages[idx])
            start_page = i + 1
            end_page = min(i + every, total)
            if every == 1:
                fname = f"{path.stem}_p{str(start_page).zfill(padding)}.pdf"
            else:
                fname = f"{path.stem}_p{str(start_page).zfill(padding)}-{str(end_page).zfill(padding)}.pdf"
            out_file = out_dir / fname
            with open(out_file, "wb") as f:
                writer.write(f)
            prog.advance(task, len(chunk))
            created += 1
            i += every

    _success(
        f"[bold]{total}[/] pages split into [bold]{created}[/] files → "
        f"[cyan]{out_dir}/[/]"
    )


# ─────────────────────────── rotate ─────────────────────────────


@app.command("rotate", context_settings={"help_option_names": []})
def rotate_cmd(
    file: Annotated[Path, typer.Argument(help="Source PDF file", metavar="FILE")],
    angle: Annotated[
        int,
        typer.Argument(help="Rotation angle: 90, 180 or 270", metavar="ANGLE"),
    ],
    pages: Annotated[
        str,
        typer.Option(
            "--pages", "-p",
            help="Pages to rotate. E.g. '1', '1-3', 'all' (default: all)",
        ),
    ] = "all",
    output: Annotated[
        Optional[Path],
        typer.Option("-o", "--output", help="Output file", metavar="OUTPUT"),
    ] = None,
    _help: Annotated[bool, typer.Option("--help", "-h", is_eager=True, callback=_make_help_cb("rotate"))] = False,
):
    """
    [bold]Rotate pages[/] in a PDF (90, 180 or 270 degrees).

    [dim]Examples:
      pdftools rotate doc.pdf 90
      pdftools rotate doc.pdf 180 --pages 1,3
      pdftools rotate doc.pdf 270 -o rotated.pdf[/]
    """
    if angle not in (90, 180, 270):
        rprint("[red]✗ Angle must be 90, 180 or 270.[/]")
        raise typer.Exit(1)

    path = _resolve(file)
    total = _page_count(path)
    to_rotate = set(_parse_page_ranges(pages, total))
    out = _output_path(output, f"{path.stem}_rotated.pdf")
    _check_overwrite(out)

    reader = PdfReader(str(path))
    writer = PdfWriter()
    for i, page in enumerate(reader.pages):
        if i in to_rotate:
            page.rotate(angle)
        writer.add_page(page)

    with open(out, "wb") as f:
        writer.write(f)

    _success(
        f"Rotated [bold]{angle}°[/] ([bold]{len(to_rotate)}[/] page{'s' if len(to_rotate) > 1 else ''}) → "
        f"[cyan]{out.name}[/]"
    )


# ───────────────────────────  open  ─────────────────────────────


@app.command("open", context_settings={"help_option_names": []})
def open_cmd(
    file: Annotated[Path, typer.Argument(help="PDF file to open", metavar="FILE")],
    _help: Annotated[bool, typer.Option("--help", "-h", is_eager=True, callback=_make_help_cb("open"))] = False,
):
    """
    [bold]Open a PDF[/] with the system default viewer.
    """
    path = _resolve(file)
    system = platform.system()
    if system == "Windows":
        import os
        os.startfile(str(path))
    elif system == "Darwin":
        subprocess.run(["open", str(path)], check=True)
    else:
        subprocess.run(["xdg-open", str(path)], check=True)
    _success(f"Opened: [cyan]{path.name}[/]")


# ───────────────────────────  main  ─────────────────────────────


if __name__ == "__main__":
    app()
