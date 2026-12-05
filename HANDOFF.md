# handoff.md

Session handoff for Seivings. Read this first; update it at the end of every working session. Last updated: 2026-12-05.

## 01 The goal

Reduce the tokens AI models spend on screenshots, images, PDFs and documents by turning them into compact text or code that keeps the **whole picture** (layout, state such as which toggle is on, chart data, diagrams), not only the words. Free for now; charge later only once people pay for something proven.

Owner: Ismaelnrj (GitHub). Repository: `Ismaelnrj/Seivings` (public). Package: `seivings` on PyPI. License: FSL-1.1-ALv2 (source available, not "open source").

## 02 Current state

| Item | State |
|---|---|
| PyPI | `0.1.0` and `0.2.0` published through trusted publishing (`.github/workflows/release.yml`, environment `pypi`); `0.2.1` waits for the owner to publish release `v0.2.1` |
| `main` | `9589cf5`, version 0.2.1 (pull requests #1, #2, #3, #4 merged) |
| Working branch | `ccr-3689a9dc-k0oyq3`, even with `main` apart from this file |
| Tests | 75 pass, 1 skipped (the live API test, opt in with `SEIVINGS_LIVE=1`) |
| Local engine (default) | RapidOCR: 1.5% of words missed on real UI screenshots (Tesseract 9.1%); reads checkbox, radio and switch state (97% on 90 controls, 0 false marks on 34 traps) |
| Claude engine | **Experimental, opt in** (`--engine claude`). Tested only with a simulated API; **never run against the live API** |
| Claude Code plugin and `/seivings:paste` | Pass `claude plugin validate`; **never run inside a real Claude Code session** |
| Usage | 0 GitHub stars; real downloads unknown (pypistats.org is not reachable from this session) |

## 03 Active files

| File | Role |
|---|---|
| `src/seivings/core.py` | Engines, verdicts, fact check (`verify`, `RAPIDOCR_SCRIPTS`), PDF and .docx |
| `src/seivings/ocr.py` | RapidOCR and Tesseract, reading order (`_reading_order`), `on_white`, `RAPIDOCR_LANGS` |
| `src/seivings/controls.py` | Checkbox, radio and switch detection |
| `src/seivings/transform.py` | Claude engine (default model `claude-sonnet-5-5`, effort `low`, structured output) |
| `src/seivings/hook.py`, `plugin/` | Claude Code plugin: Read hook and `/seivings:paste` |
| `src/seivings/cli.py`, `mcp_server.py`, `tokens.py` | Command line, MCP server, token math |
| `benchmarks/bench.py` | Local engine savings table in the README (must match a fresh run) |
| `benchmarks/whole_picture.py` | Claude engine benchmark; costs money, only with `--run` |
| `tests/fixtures/` | Real browser screenshots with exact page text; generators in `*.js` |

## 04 Changes made

- 0.1.0: CLI, Python API, MCP server, token estimates from Anthropic's formula, verdicts, PDF and .docx, FSL license, CI and PyPI release.
- Real screenshot fixes: glued words, wrong layout mode, faint gray text; monospace detection by fitting word width to letter count.
- Claude engine with OCR fact check and local fallback; RapidOCR as default local engine; column aware reading order; edge based chart detector.
- Claude Code plugin (Read hook) and marketplace; `/seivings:paste` for clipboard screenshots.
- 0.2.0: checkbox, radio and switch detection; security policy, bug form, privacy notes; code, security and cleanup reviews applied.
- Audit fixes: sidebar text no longer lands between a label and its value; Claude engine opt in; slivers no longer take 36 s; absolute README links.
- 0.2.1 (pull request #4, merged; not on PyPI yet): fact check reads every alphabet and flags unreadable scripts; covered languages (`spa`, `fra`, `deu`, `pol` and 16 more) stay on RapidOCR; README states exact language coverage and the missing "¡".

## 05 What failed + why

Wrong assumptions, ruled out with evidence. Do not retry them.

| Assumption | Why it was wrong |
|---|---|
| Synthetic renders represent real screenshots | Real browser screenshots exposed three bugs the synthetic tests hid |
| Tesseract is good enough | 9.1% of words missed on real UI against 1.5% for RapidOCR |
| Tesseract `psm 11` works as a fact checker | Word recall 81% on chat and 67% on settings, no better than the normal mode |
| Ink width per letter detects monospace fonts | Short and long words differ; a line fit of width against letters works |
| RapidOCR's orientation classifier is harmless | It flipped and garbled correct lines; `use_cls=False` |
| Text area share detects charts | Could not separate dashboards from text pages; edge density far from text works |
| Extracting words is the goal | The owner wants the whole picture transformed |
| "PDFs first" | The owner's priority is screenshots and images |
| Claude Code hooks can convert pasted images | The prompt hook cannot see or replace images; `/seivings:paste` covers it |
| This session can publish GitHub releases | GitHub returns 403 for this session type; the owner publishes releases |
| `auto` may use Claude when a key is set | Contradicted the experimental label and billed users silently |
| Tuned control detector scores predict new styles | First sight scores were 78%, 31%, 57% and 95% |
| A waitlist tests willingness to pay | Only money does: pre orders or paid pilots |
| RapidOCR's bundled model is English only | It reads Latin languages with accents, Greek, Chinese and Japanese; not Cyrillic, Arabic, Hebrew, Devanagari, Korean or Thai; it has no "¡" |
| Tesseract is better for Spanish | On UI screenshots 90.7% against 100% for RapidOCR; Tesseract only wins on "¡" |

## 06 Next step

1. **Owner publishes release `v0.2.1`** (tag `v0.2.1`, target `main`) → watch `release.yml`, then check a clean `pip install -U seivings` converts the fixtures as the tests expect.
2. **Owner tries the plugin** on a real machine: `pipx install seivings`, then `/plugin install seivings --marketplace Ismaelnrj/Seivings`; read a screenshot inside a project; try `/seivings:paste`.
3. **Live check of the Claude engine** when the owner provides an API key through the secure credential form: one call, then `python benchmarks/whole_picture.py --run` (about $0.15). Keep it if it answers at least 9 of 10 visual questions with at most 20% of the image's tokens.
4. **Free local improvements**: gray placeholder text in empty fields, phone status bar noise, dashboard card reading order, Mac and Windows CI runs.

Parked (decide later): restoring "¡" (proposal reviewed: 1 to 2 days, weak at 14 px text); hosted service and other money ideas (test with pre orders first); shrinking images that cannot become text.
