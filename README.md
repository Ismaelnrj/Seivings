# Seivings

**Transform screenshots, scans, PDFs and documents into compact text or code that keeps the whole picture, so AI models spend fewer tokens reading them.**

Plain OCR only gives you the words. Seivings also keeps what the words alone miss: which toggle is on, who wrote each chat message, the numbers behind a chart, the arrows in a diagram. Every image becomes the most compact format that fits it:

| The image shows | Seivings writes |
|---|---|
| Code | The code itself, with exact indentation |
| A chart | Python: the data, plus a short matplotlib snippet that redraws it |
| A diagram or flowchart | Mermaid |
| A table | Markdown table |
| An app or web UI | An indented outline with on screen text in quotes and state in brackets |
| A document page | Markdown with headings, lists and tables |
| A terminal or log | The text exactly as shown |

For example, a settings screenshot becomes:

```text
card "Notification settings"
  "Choose how and when we contact you."
  toggle "Email alerts" [on]: "Get an email when a build fails."
  toggle "Weekly digest" [off]: "A summary of activity every Monday at 9:00."
  toggle "Mentions" [on]: "Notify me when someone mentions @me in a comment."
  toggle "Marketing" [off]: "Product news and offers. You can unsubscribe at any time."
  button "Save changes" (dark)
```

That is about 120 tokens instead of 1,196 for the image, and the reader still knows which settings are on. OCR text alone cannot tell you that. (This example shows the format; the whole picture benchmark below measures real transforms.)

## Two engines

| | `claude` (opt in, experimental) | `local` (default) |
|---|---|---|
| What it keeps | The whole picture: text, layout, state, chart data, diagrams | The words, in reading order, with code indentation, plus which checkboxes, radio buttons and switches are on |
| How | A Claude vision model transforms the image once, then local OCR fact checks every on screen text | OCR on your machine (RapidOCR, or Tesseract) |
| Cost | Your Anthropic API usage, see below | Free |
| Privacy | The image is sent to Anthropic | Nothing leaves your machine |

`local` is the default. Turn on `claude` with `--engine claude` or `SEIVINGS_ENGINE=claude`; it needs `ANTHROPIC_API_KEY`. If a Claude call fails (network, refusal, bad key), Seivings falls back to local OCR and says so.

> **The `claude` engine is experimental.** Its code is covered by tests with a simulated API, but it has not yet been checked against the live API. Until it has, rely on the `local` engine for anything important.

### Checkboxes, radio buttons and switches (local engine)

OCR reads "Remember me" the same whether its box is ticked or not. The local engine also looks at the pixels beside each line of text and marks the state:

```text
[x] Remember me on this device      ( ) Free
[ ] Subscribe to the newsletter     (*) Pro
Dark mode [on]                      Desktop notifications [off]
```

It prefers silence to guessing: a control is only marked when its shape and state are clear, and radio buttons must come in a group. On 90 controls in 14 test screenshots with different styles, sizes, themes and resolutions, it reads 97% correctly, with no false marks on 34 lookalike icons (status dots, avatars, toolbar icons) or on plain text full of O's and zeros. Those screenshots also guided its tuning; on first sight of each set, before fixes, it scored 78%, 31%, 57% and 95%. Expect lower numbers on styles it has not seen.

### What a transform costs

For one full HD screenshot (2,691 image tokens), when the model doing the real work is Claude Opus 5.5:

| Transform model | Transform cost | Opus reads the text | Total | vs Opus reading the image ($0.0108) |
|---|---:|---:|---:|---|
| `claude-haiku-5-5` | $0.0005 | $0.0016 | $0.0021 | 81% cheaper |
| `claude-sonnet-5-5` (default) | $0.0094 | $0.0016 | $0.0110 | About the same, but about 85% less context used |
| `claude-opus-5-5` | $0.0188 | $0.0016 | $0.0204 | 89% more expensive for one use |

Every transform saves context space, which matters most in long agent sessions where an image is carried through every turn. Saving money on a single read needs a cheaper transform model than the reader, so pass `--model claude-haiku-5-5` when cost matters more than accuracy on complex images. Seivings prints the exact cost of each transform from the API's usage report.

### The fact check

A transform can invent details, and the model reading it never sees the image to notice. So after every transform Seivings runs local OCR and checks each on screen text in the output against what OCR found. If more than 15% cannot be confirmed, the verdict becomes `review` and the unconfirmed texts are listed.

## Install

Python 3.10 or newer. No system packages are needed.

```bash
pip install seivings

# with the MCP server for AI agents
pip install "seivings[mcp]"
```

For the `claude` engine, set your key: `export ANTHROPIC_API_KEY=...`.

Local OCR uses RapidOCR, whose model is bundled (about 380 MB installed, mostly numpy, OpenCV and the ONNX runtime). That model reads Latin script languages (English, Spanish, Portuguese, French, German, Italian and more, with their accents), Greek, Chinese and Japanese. It cannot read Cyrillic, Arabic, Hebrew, Devanagari, Korean or Thai, and it never outputs the Spanish opening "¡" (it has no such character), although "¿", "ñ" and accented letters come out fine.

`--lang` takes Tesseract language codes, joined with `+` for mixed text. For languages the bundled model covers (`eng`, `spa`, `por`, `fra`, `deu`, `ita`, `cat`, `nld`, `dan`, `swe`, `nor`, `fin`, `pol`, `ces`, `tur`, `ron`, `hun`, `chi_sim`, `chi_tra`, `jpn`), Seivings keeps RapidOCR. Any other language (for example `rus`, `ara`, `vie`, `ell`) switches to [Tesseract](https://github.com/tesseract-ocr/tesseract), which you install yourself with the language packs you need.

On UI screenshots (synthetic browser renders), RapidOCR read 100% of words in English, Spanish, German, Polish and French, against 90.7% to 97.8% for Tesseract. For Spanish text where the exact "¡" matters, use `--ocr tesseract --lang spa`, which keeps it at the cost of more word errors.

## Usage

```bash
seivings screenshot.png                     # text to stdout, summary to stderr (local, private)
seivings -e claude shot.png                 # whole picture transform (experimental, needs a key)
seivings -e claude --model claude-haiku-5-5 shot.png   # cheapest Claude transform
seivings report.pdf -o out/                 # writes out/report.pdf.txt
seivings docs/ --json                       # every supported file in a folder, as JSON
seivings -c                                 # swap the screenshot on your clipboard for its text
```

The text goes to stdout and the summary goes to stderr, so you can pipe the text anywhere. A summary looks like this:

```text
settings.png | original ~1,196 tok | text ~94 tok | saved 92% | OCR confidence 100% | verdict: use_text
```

Options: `--engine auto|claude|local`, `--model`, `--effort low|medium|high` (default `low`), `--mode auto|text|code` (layout hint), `--ocr auto|rapidocr|tesseract`, `--tier high|standard` (image pricing tier for the estimate), `--fence LANG`, `-q`. The engine and model can also come from `SEIVINGS_ENGINE` and `SEIVINGS_MODEL`.

### Verdicts

| Verdict | Meaning | What to do |
|---|---|---|
| `use_text` | The text is cheaper, and it was confirmed (or OCR was confident). | Send the text. |
| `review` | Unconfirmed on screen text, a photo described in words, low OCR confidence, or (local engine) charts the text cannot carry. | Check the notes before trusting it. |
| `keep_original` | Nothing readable, or the text costs as much as the image. | Send the original. |

### Python

```python
from seivings import convert

result = convert("dashboard.png")         # also .pdf and .docx
print(result.text)                        # e.g. Python that redraws the chart
print(result.content_kind, result.verdict, result.saved_pct, result.transform_cost_usd)
```

## Use with claude.ai or any chat

Claude in a browser cannot run Seivings, so convert the screenshot before you paste it:

1. Take the screenshot to the clipboard (Windows: Win+Shift+S, Mac: Cmd+Ctrl+Shift+4).
2. Run `seivings -c` in a terminal.
3. Paste into the chat (Ctrl+V or Cmd+V). Claude gets the text instead of the image.

When the verdict says the text would lose something, such as a chart, Seivings leaves the image on the clipboard and says so, so pasting never makes things worse. On Linux, `-c` needs `wl-clipboard` or `xclip`.

On the author's Windows PC, Seivings estimated two everyday screenshots at about 1,408 and 2,340 image tokens, and their text at 362 and 390 tokens (74% and 83% fewer).

### Several screenshots: text plus one small picture

When you need Claude to see where things are or how they look, but you have several screenshots, send their text together with one small, numbered contact sheet instead of the full pictures:

```bash
seivings -c --sheet sheet.png shot1.png shot2.png shot3.png
```

The text is copied to the clipboard, each part headed with its tile number (`==> 3. shot3.png <==`), and `sheet.png` holds all the screenshots shrunk onto one picture, numbered in the same order. Paste the text and attach `sheet.png`. On six test screenshots (`evals/qa-run-screenshots` plus `tests/fixtures/settings.png`) the sheet costs about 336 tokens and the text about 334, against about 24,686 for the six full pictures, by Anthropic's formula. Whether answers about layout stay as good is not measured yet; until it is, send the original when the details matter.

## Use with AI agents

### Claude Code plugin (automatic)

When Claude reads a screenshot or image in your project, it gets the Seivings text instead, with no action from you.

```bash
pipx install seivings                              # puts seivings-hook on your PATH
claude plugin marketplace add Ismaelnrj/Seivings
claude plugin install seivings@seivings
```

Then restart Claude Code. On Windows, if `pipx` is missing: `py -m pip install --user pipx`, then `py -m pipx ensurepath`, then open a new terminal. Tests run on Linux, macOS and Windows.

How it behaves:

- Only images inside the project folder are converted, and only when the verdict is `use_text`. Everything else reaches Claude unchanged.
- Your permission rules still apply. An image that a `Read` deny or ask rule in your Claude Code settings might cover is left alone, so Claude Code refuses it or asks you as usual. Seivings approves only the read of the text file it wrote.
- The text starts with a one line note saying it replaced an image. If Claude needs the pixels, it reads the same file again and gets the original.
- Conversions are cached by file content, so each screenshot is converted (and paid for) once. A screenshot saved again under the same name after a change is converted again.
- It uses the local engine unless you set `SEIVINGS_ENGINE=claude` where Claude Code runs.
- Images pasted straight into the chat are not files, and Claude Code hooks cannot change them. For those, copy the screenshot and type `/seivings:paste` instead of pasting: Claude receives the Seivings text instead of the image. Add what you want after it, for example `/seivings:paste why does this test fail?`
- `SEIVINGS_HOOK=off` turns it off.

Measured in Claude Code 2.1.337 on [`settings.png`](https://github.com/Ismaelnrj/Seivings/blob/main/tests/fixtures/settings.png) (1280 x 720): reading it as an image added 1,308 tokens to the conversation, reading it through the plugin 312, so **76% less**, with the same correct answer. That is less than the 92% the command line reports, because the plugin's note and the line numbers Claude Code adds to every text file cost tokens too. The plugin also adds about 40 tokens to every request for the `/seivings:paste` command.

### Any coding agent

Add this to your project's `CLAUDE.md` (or your agent's instructions file):

```markdown
## Reading images and PDFs
Before opening a screenshot, scanned page or PDF, run `seivings <file>`.
Use its text when the verdict is use_text. Open the original only when the
verdict is review or keep_original, or when you need exact colors or pixels.
```

### MCP server

Claude Code:

```bash
claude mcp add seivings -- seivings-mcp
```

Claude Desktop and other MCP clients:

```json
{
  "mcpServers": {
    "seivings": { "command": "seivings-mcp", "env": { "ANTHROPIC_API_KEY": "your key" } }
  }
}
```

The server exposes one tool, `read_as_text(path, mode)`. It only opens supported image, PDF and .docx files, so it cannot be used to read arbitrary files such as keys or configs.

## Benchmarks

### Local OCR on real browser screenshots

Screenshots of a chat app, a dashboard and a settings page, rendered by Chromium ([`tests/fixtures`](https://github.com/Ismaelnrj/Seivings/tree/main/tests/fixtures)), scored against the exact page text:

| Engine | Words missed or wrong | Code lines wrong (114 lines) |
|---|---:|---:|
| Tesseract | 9.1% | 20 |
| RapidOCR (default) | 1.5% | 7 |

### Token savings with the local engine

From [`benchmarks/bench.py`](https://github.com/Ismaelnrj/Seivings/blob/main/benchmarks/bench.py), on synthetic renders (cleaner than real screenshots, so read accuracy as a best case):

| Input | As image/PDF | As text | Saved | Text accuracy | Verdict |
|---|---:|---:|---:|---:|---|
| Code, retina editor window (1600x1000, dark) | 2,088 | 180 | 91% | 100.0% | `use_text` |
| Docs page, full HD screenshot (1920x1080) | 2,691 | 168 | 94% | 100.0% | `use_text` |
| Phone screenshot (1170x2532) | 3,822 | 167 | 96% | 100.0% | `use_text` |
| Tight 1x crop of a paragraph | 133 | 168 | n/a | 100.0% | `keep_original` |
| Bar chart, no text | 2,088 | 0 | n/a | n/a | `keep_original` |
| 10 page text PDF (Letter) | 23,320 | 8,386 | 64% | 100.0% (text layer) | `use_text` |
| 1 page scanned PDF | 1,496 | 167 | 89% | 99.9% | `use_text` |

### Whole picture: does the reader still get it right?

[`benchmarks/whole_picture.py`](https://github.com/Ismaelnrj/Seivings/blob/main/benchmarks/whole_picture.py) asks a reader model 10 questions about four real screenshots, three ways: with the image, with the Seivings transform, and with local OCR text only. Several questions can only be answered from visuals (which toggles are on, how many bars, bar or line chart, which form field is still empty). It reports accuracy and the reader's exact input tokens.

**Not run yet.** It needs an API key and costs about $0.15: `python benchmarks/whole_picture.py --run`. This is the number that decides whether transforms are good enough, and it belongs in this table once measured.

## How the numbers are estimated

- **Images**: `ceil(width / 28) * ceil(height / 28)` tokens, after the same downscaling Claude applies (2,576 px and 4,784 tokens at most on Claude 4.7 and later; 1,568 px and 1,568 tokens on older models). Source: [Anthropic vision docs](https://platform.claude.com/docs/en/build-with-claude/vision).
- **PDFs**: each page costs its page image (1,568 tokens at most) plus its extracted text. Source: [Anthropic PDF docs](https://platform.claude.com/docs/en/build-with-claude/pdf-support).
- **Text**: characters divided by 3.5, chosen to overestimate, so real savings are usually a little higher.
- **Transform cost**: exact input and output tokens from the API, times list prices (November 2026).

## Limitations

- Transforms can still miss or misread details; the fact check catches invented text, not wrong colors or miscounted bars. Read the notes on `review` verdicts.
- Chart values that are not printed on the chart are estimates, marked `# estimated`.
- The local engine reads words and the state of common checkboxes, radio buttons and switches, but not placeholders, colors or charts. Unusual control styles may be left unmarked.
- Scanned PDF pages are transformed; PDF pages with a text layer use that text, so their pictures are not described yet.
- Images embedded inside .docx files are not converted yet.
- Sideways text without a rotation tag (a page scanned on its side) cannot be read; the verdict becomes `review` and says to turn the image upright. Phone photos carry a rotation tag and are turned upright automatically.
- The local engine drops the Spanish "¡" (`¡Hola!` comes out as `Hola!`); see Install for the scripts it reads.
- The fact check of the `claude` engine can only confirm text in scripts the local OCR reads. Text in other scripts (Russian, Arabic and so on) is reported as unchecked and the verdict becomes `review`.

## Privacy, safety and support

- **Seivings collects nothing.** It has no servers, no accounts and no tracking. Its author never sees your files, your keys or how you use it.
- **The `local` engine keeps everything on your machine.** Use it (`--engine local`) for anything private or confidential.
- **The `claude` engine sends each image to Anthropic** with your own API key, under Anthropic's terms, and Anthropic bills you directly. Only send images you are allowed to share with Anthropic.
- **Check what matters.** Seivings is provided as is, without warranty (see the license). Read the notes on `review` verdicts, and check transformed code before running it.
- **Support is best effort**, through GitHub issues. Issues are public, so never attach screenshots containing passwords, keys or personal data.
- **Security problems** go privately through [SECURITY.md](https://github.com/Ismaelnrj/Seivings/blob/main/SECURITY.md).

## License

Seivings is **source available** under the [Functional Source License 1.1, Apache 2.0 Future License](https://github.com/Ismaelnrj/Seivings/blob/main/LICENSE.md) (FSL-1.1-ALv2).

- **You can** use it for free, at home or at work, read and change the code, share copies, and contribute.
- **You cannot** offer Seivings, or a product with the same or substantially similar functionality, as a commercial product or service that competes with it.
- **Two years after each release**, that release becomes available under the Apache License 2.0.
- **The Seivings name** is not licensed for use by others.

This summary is not legal advice; [LICENSE.md](https://github.com/Ismaelnrj/Seivings/blob/main/LICENSE.md) is the binding text.

## Contributing

Bug reports with a sample image (where you can share one) help the most. See [CONTRIBUTING.md](https://github.com/Ismaelnrj/Seivings/blob/main/CONTRIBUTING.md).

## Roadmap

- Run and publish the whole picture benchmark.
- PDFs through the Claude Code plugin, not only images.
- A shrunk image option for pictures where words cannot carry the meaning.
- Transform the pictures inside text layer PDF pages and .docx files.
- Batch processing of whole folders through the Message Batches API, at half the price.
