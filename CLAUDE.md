# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

This project uses [uv](https://github.com/astral-sh/uv) for dependency and environment management.

```bash
# Install dependencies
uv sync

# Run the CLI
uv run python main.py --help
uv run python main.py info doc.pdf
```

There are no tests or linting configured yet.

## Architecture

The entire application lives in a single file: [main.py](main.py).

- **Framework**: [Typer](https://typer.tiangolo.com/) for the CLI, [Rich](https://rich.readthedocs.io/) for terminal output, [pypdf](https://pypdf.readthedocs.io/) for PDF manipulation.
- **Entry point**: `app = typer.Typer(...)` with each subcommand registered via `@app.command("name", context_settings={"help_option_names": []})`.
- **Page spec parsing**: `_parse_page_ranges(spec, total)` converts human-readable page specs (`"1,3-5,all"`) into 0-based index lists. All user-facing page numbers are 1-based; internal indices are 0-based.
- **Output path**: `_output_path(output, default_name)` resolves the `-o` option or falls back to a default filename in cwd.
- **Per-command `--help`**: Each command's built-in Typer help is disabled. Instead, `_make_help_cb(command)` generates a callback that reads the matching `### \`command\`` section from `README.md` (up to the next `###`) and renders it with `rich.markdown.Markdown`. `_readme_section(command)` does the extraction.
- **Commands**: `open`, `info`, `merge`, `reorder`, `delete`, `extract`, `split`, `rotate`.

## README as source of truth

**README.md is the single source of documentation.** When adding or modifying a command:
1. Keep the `### \`command\`` section in README.md up to date — this is what users see via `--help`.
2. Each section must start with `### \`command-name\`` and ends at the next `###` heading.
3. Do not duplicate usage examples between docstrings and README — the docstring in the command can be removed or kept minimal since `--help` reads from README.
