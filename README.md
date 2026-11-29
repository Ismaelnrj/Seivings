# Seivings

**Turn screenshots, scans, PDFs and Word documents into compact text, so AI models spend fewer tokens reading them.**

Seivings runs on your machine. The conversion itself costs zero tokens, and every file comes with an honest verdict: use the text, review it, or keep the original.

```console
$ seivings snippet.png
import json
from pathlib import Path


def load_config(path: str) -> dict:
    """Read a JSON config, falling back to defaults."""
    defaults = {"retries": 3, "timeout": 10.0, "verbose": False}
    ...
snippet.png | original ~814 tok | text ~117 tok | saved 86% | OCR confidence 84% | verdict: use_text
```

## Measured savings

From [`benchmarks/bench.py`](benchmarks/bench.py), using Claude's image pricing for Claude 4.7 and later models:

| Input | As image/PDF | As text | Saved | Text accuracy | Verdict |
|---|---:|---:|---:|---:|---|
| Code, retina editor window (1600x1000, dark) | 2,088 | 180 | 91% | 99.8% | `use_text` |
| Docs page, full HD screenshot (1920x1080) | 2,691 | 168 | 94% | 99.9% | `use_text` |
| Phone screenshot (1170x2532) | 3,822 | 168 | 96% | 99.7% | `use_text` |
| Tight 1x crop of a paragraph | 133 | 168 | n/a | 99.9% | `keep_original` |
| Bar chart, no text | 2,088 | 0 | n/a | n/a | `keep_original` |
| 10 page text PDF (Letter) | 23,320 | 8,386 | 64% | 100.0% (text layer) | `use_text` |
| 1 page scanned PDF | 1,496 | 168 | 89% | 99.9% | `use_text` |

Two rows say `keep_original` on purpose. A small, tightly cropped screenshot is already cheap, so its text can cost more than the image. A chart carries its meaning in shapes, not words. Seivings tells you instead of pretending.

The samples are synthetic renders, which are cleaner than real screenshots. Read the accuracy column as a best case and run the benchmark on your own files before relying on it.

## Why it works

Models read an image as a grid of 28 by 28 pixel patches, and every patch is a token. A full HD screenshot costs about 2,700 tokens on current Claude models even when it only holds a paragraph. The same paragraph as text costs under 200. PDFs cost more than people expect, because every page is sent as an image *and* as text, so dropping the page images alone saves up to 1,568 tokens per page.

## Features

- **Images** (PNG, JPG, WebP, BMP, GIF, TIFF): local OCR with Tesseract, dark mode screenshots handled automatically.
- **Code, terminals, tables**: rebuilds indentation and spacing from word positions, so pasted code still runs.
- **PDFs**: reads the text layer directly and only OCRs pages that are scanned.
- **Word documents** (.docx): paragraphs and tables.
- **A verdict for every file**: `use_text`, `review` or `keep_original`.
- **Savings estimate** from Anthropic's published image token formula.
- **Three ways in**: command line, Python API, and an MCP server for AI agents.

## Install

Seivings needs Python 3.10 or newer, plus Tesseract for images and scanned pages. Text PDFs and .docx files work without Tesseract.

```bash
pip install "git+https://github.com/Ismaelnrj/Seivings.git"

# with the MCP server for AI agents
pip install "seivings[mcp] @ git+https://github.com/Ismaelnrj/Seivings.git"
```

Install Tesseract:

| System | Command |
|---|---|
| macOS | `brew install tesseract` |
| Ubuntu, Debian | `sudo apt install tesseract-ocr` |
| Windows | Run the installer from [UB Mannheim](https://github.com/UB-Mannheim/tesseract/wiki). Seivings finds the default install folder on its own. |

For other languages install the language pack (for example `sudo apt install tesseract-ocr-spa`) and pass `--lang spa`, or `--lang eng+spa` for mixed text. If Tesseract lives somewhere unusual, set `SEIVINGS_TESSERACT` to its path.

## Usage

```bash
seivings screenshot.png              # text to stdout, savings summary to stderr
seivings --mode code snippet.png     # force layout mode for code, terminals, tables
seivings report.pdf -o out/          # writes out/report.pdf.txt
seivings docs/ --json                # every supported file in a folder, as JSON
seivings --clipboard | pbcopy        # convert the image on your clipboard (macOS)
seivings shot.png --fence python     # wrap the result in a Markdown code block
```

The text goes to stdout and the summary goes to stderr, so you can pipe the text anywhere without the report getting mixed in. Add `-q` to hide the summary.

**Modes.** `text` keeps reading order and is the cheapest. `code` keeps indentation, alignment and blank lines. `auto` (the default) picks one per file by looking at punctuation and indentation.

**Tiers.** Savings are estimated for Claude 4.7 and later models by default. Pass `--tier standard` for older models, which downscale images more and therefore charge less for large ones.

### Verdicts

| Verdict | Meaning | What to do |
|---|---|---|
| `use_text` | The text is cheaper and OCR is confident. | Send the text. |
| `review` | Low OCR confidence, or most of the image is not text. | Skim the text against the original before trusting it. |
| `keep_original` | No text found, or the text costs as much as the image. | Send the original. |

### Python

```python
from seivings import convert

result = convert("screenshot.png")          # also .pdf and .docx
print(result.text)
print(result.verdict, result.saved_pct)     # "use_text", 91.4
print(result.to_dict())                     # everything, JSON ready
```

## Use with AI agents

### Claude Code and other coding agents

No extra setup is needed after installing. Add this to your project's `CLAUDE.md` (or your agent's instructions file):

```markdown
## Reading images and PDFs
Before opening a screenshot, scanned page or PDF, run `seivings <file>`.
Use its text when the verdict is use_text. Open the original only when the
verdict is review or keep_original, or when you need colors or visual layout.
```

### MCP server

Install with the `mcp` extra, then register the server.

Claude Code:

```bash
claude mcp add seivings -- seivings-mcp
```

Claude Desktop and other MCP clients (`claude_desktop_config.json` or equivalent):

```json
{
  "mcpServers": {
    "seivings": { "command": "seivings-mcp" }
  }
}
```

The server exposes one tool, `read_as_text(path, mode)`. It only opens supported image, PDF and .docx files, so it cannot be used to read arbitrary files such as keys or configs.

## How the numbers are estimated

- **Images**: `ceil(width / 28) * ceil(height / 28)` tokens, after the same downscaling Claude applies (2,576 px and 4,784 tokens at most on Claude 4.7 and later; 1,568 px and 1,568 tokens on older models). Source: [Anthropic vision docs](https://platform.claude.com/docs/en/build-with-claude/vision).
- **PDFs**: each page costs its page image (fitted to 1,568 tokens at most on every model) plus its extracted text. Source: [Anthropic PDF docs](https://platform.claude.com/docs/en/build-with-claude/pdf-support).
- **Text**: characters divided by 3.5. There is no offline tokenizer for current Claude models, so this rate is chosen to overestimate text tokens. Real savings are usually a little higher than reported.

Other providers price images with different formulas, so treat the numbers as Claude specific.

## Limitations

- OCR makes mistakes, most often `l`, `1` and `I`; `0` and `O`; and runs of underscores. Read code before you run it.
- Text cannot carry charts, diagrams, photos, colors or UI layout. That is what the `review` and `keep_original` verdicts are for.
- Handwriting recognition is poor.
- Token counts are estimates, not billing records.
- Images embedded inside .docx files are not converted yet.

## Benchmark

```bash
python benchmarks/bench.py
```

Prints the table above from freshly generated samples.

## License

Seivings is **source available** under the [Functional Source License 1.1, Apache 2.0 Future License](LICENSE.md) (FSL-1.1-ALv2).

- **You can** use it for free, at home or at work, read and change the code, share copies, and contribute.
- **You cannot** offer Seivings, or a product with the same or substantially similar functionality, as a commercial product or service that competes with it.
- **Two years after each release**, that release becomes available under the Apache License 2.0.
- **The Seivings name** is not licensed for use by others.

This summary is not legal advice; [LICENSE.md](LICENSE.md) is the binding text.

## Contributing

Bug reports with a sample image (where you can share one) help the most. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Roadmap

- Exact token counts through Anthropic's token counting API, as an option.
- Images inside .docx and .pptx files.
- Watch a screenshots folder and convert new files automatically.
- Standalone binaries that do not need Python.
