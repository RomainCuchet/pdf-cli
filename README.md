# pdftools 🗂️

A Python CLI for sovereign PDF manipulation.

## Installation

```bash
pip install typer pypdf rich
```

## Usage

```bash
python main.py --help
python main.py <command> --help
```

---

## Commands

### `open` — Open a PDF

```bash
python main.py open report.pdf
```

### `info` — Display PDF information

```bash
python main.py info report.pdf
```

### `merge` — Merge multiple PDFs

```bash
# Simple merge (output: merged.pdf)
python main.py merge a.pdf b.pdf c.pdf

# With custom output name
python main.py merge a.pdf b.pdf -o result.pdf
```

### `reorder` — Move a block of pages

By default, moves a block of consecutive pages to a target position.

```bash
# Move page 3 to the first position
python main.py reorder doc.pdf 3 --to 1

# Move pages 2 to 4 to the last position
python main.py reorder doc.pdf 2-4 --to -1 -o reordered.pdf
```

`--to` accepts negative indices: `-1` = last page, `-2` = second to last, etc.

With `--strict`, specify the exact order of all pages:

```bash
# Reverse a 3-page PDF
python main.py reorder doc.pdf 3,1,2 --strict

# With a range
python main.py reorder doc.pdf "2-4,1" --strict -o reordered.pdf
```

### `delete` — Delete pages

```bash
# Delete page 1
python main.py delete doc.pdf 1

# Delete multiple pages
python main.py delete doc.pdf "2,4,6" -o trimmed.pdf

# Delete a range
python main.py delete doc.pdf 5-10
```

### `extract` — Extract pages

```bash
# Extract pages 1 to 5
python main.py extract report.pdf 1-5

# Specific pages
python main.py extract report.pdf "1,3,7-9" -o extracted.pdf
```

### `split` — Split into multiple files

```bash
# One page per file
python main.py split report.pdf

# Into a specific directory
python main.py split report.pdf -o ./pages/

# Groups of 3 pages
python main.py split report.pdf --every 3
```

### `rotate` — Rotate pages

```bash
# Rotate the entire PDF by 90°
python main.py rotate doc.pdf 90

# Rotate specific pages only
python main.py rotate doc.pdf 180 --pages 1,3

# 270° with a custom output name
python main.py rotate doc.pdf 270 -o rotated.pdf
```

## Page syntax

| Syntax    | Meaning                  |
|-----------|--------------------------|
| `1`       | Page 1 only              |
| `1,3,5`   | Pages 1, 3 and 5         |
| `2-5`     | Pages 2 through 5        |
| `1,3-5,8` | Pages 1, 3, 4, 5 and 8   |
| `all`     | All pages                |

Page numbers are **1-based** (first page = 1).
