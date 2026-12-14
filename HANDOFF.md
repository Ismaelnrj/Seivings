# handoff.md

Session handoff for Seivings. Read this first; update it at the end of every working session. Last updated: 2026-12-05 (second session of the day).

## 01 The goal

**Audience (owner, 2026-12-06): people using Claude Code and people using claude.ai chat in a browser.** They should not have to install Claude Code.

**The owner's vision (2026-12-07):** people paste a screenshot into Claude Code or claude.ai and, following rules they set, it is read through Seivings automatically. Conversion must happen before the image reaches Claude (once Claude has the image, the tokens are spent), so the automatic part is a helper in front of Claude: a browser extension for claude.ai (chat and Claude Code on the web), the plugin for files in Claude Code. `seivings -c` is the manual bridge and the quality test, not the product.

**Guiding principle (owner, 2026-12-08): as few steps and as little friction as possible**, so people love it, use it and pay for it. Steps the user adds per screenshot today: Claude Code plugin 0 (files Claude reads); `seivings -c` +1; web page +3 (open, choose, copy); a claude.ai browser extension would be 0. Biggest one-time friction: installing Python and 430 MB for the command line.

**Phones (owner, 2026-12-07): must work too.** Seivings cannot run on a phone today, and the Claude phone apps accept no extensions. Proposed (not decided): build the browser OCR core once and ship it first as a web page that works on any phone or computer (share or paste a screenshot, copy the text, paste into Claude), then wrap the same core as the claude.ai extension. Competition on phones: built-in text copy (iPhone Live Text, Google Lens) already extracts words for free; Seivings must win on layout, control states and the verdict.

**Decisions (owner, 2026-12-06):** the repository stays public (PyPI already publishes the full source, and the plugin installs from GitHub); copying is limited by the FSL license and by keeping the tuning screenshots private (never committed). Trademark for "Seivings": later, only if it grows. Money: owner wants a plan before anything else; the advice given is in 06.

Reduce the tokens AI models spend on screenshots, images, PDFs and documents by turning them into compact text or code that keeps the **whole picture** (layout, state such as which toggle is on, chart data, diagrams), not only the words. Free for now; charge later only once people pay for something proven.

Owner: Ismaelnrj (GitHub). Repository: `Ismaelnrj/Seivings` (public). Package: `seivings` on PyPI. License: FSL-1.1-ALv2 (source available, not "open source").

## 02 Current state

| Item | State |
|---|---|
| PyPI | `0.1.0` to `0.2.6` published through trusted publishing (`.github/workflows/release.yml`, environment `pypi`); 0.2.5 checked with a clean install |
| `main` | `8547f64`, version 0.2.7 (pull requests #1 to #13 merged, 2026-12-14): adds the contact sheet, the €99 pilot and qualification line, Store listing headline, privacy choices; site republished. Release `v0.2.7` waits for the owner (needed for the sheet on the owner's PC); `v0.2.6` is on PyPI |
| Working branch | `ccr-3689a9dc-k0oyq3`, even with `main` apart from this file |
| Tests | 85 pass, 1 skipped here (live API test, opt in with `SEIVINGS_LIVE=1`); CI runs Ubuntu (3.10, 3.13), Windows and macOS (3.13) |
| Local engine (default) | RapidOCR: 1.5% of words missed on real UI screenshots (Tesseract 9.1%); reads checkbox, radio and switch state (97% on 90 controls, 0 false marks on 34 traps) |
| Claude engine | **Experimental, opt in** (`--engine claude`). Tested only with a simulated API; **never run against the live API** |
| Claude Code plugin | **Works in real Claude Code 2.1.337** (headless runs, default and auto mode): settings.png cost 1,308 tokens as an image, 312 through the 0.2.2 hook (76% less), same correct answer. `/seivings:paste` still untested (needs a real clipboard) |
| Windows, clipboard route | Works on the owner's Windows 11 PC (Python 3.14.3): `seivings --clipboard \| Set-Clipboard` turned a screenshot of ~1,408 image tokens into ~362 text tokens (74%), verdict `use_text`. In Windows PowerShell 5.1, run `[Console]::OutputEncoding = [System.Text.Encoding]::UTF8` first or accents are garbled |
| Owner's claude.ai test | 4 of 10 screenshots so far: 74%, 83%, 84%, 77% fewer tokens (Seivings' estimates), all `use_text`. Answer quality: 4 of 4 as good as with the image (owner: the 4th matched the screenshot exactly). `seivings -c` 0.2.4 works on the owner's Windows PC; accents arrive intact |
| Web page (`web/`) | Version 1, **published with GitHub Pages on 2026-12-09** (owner turned on Pages, Source: GitHub Actions; this session runs `pages.yml`) at https://ismaelnrj.github.io/Seivings/ with `teams.html` and `privacy.html`: in-browser OCR, reading order, token estimate, verdicts incl. chart detection. Same verdict as Python on 70 of 71 images, text 97.6% identical at the median; 1.3 to 2.5 s per screenshot with 4 threads in desktop Chromium (coi-serviceworker gives threads on GitHub Pages). Phone speed not measured. Not ported: control marks, code mode. CI job `web` checks it against Python on every push. Publishing: manual workflow `pages.yml`, needs the owner to turn on Pages (Settings, Pages, Source: GitHub Actions) |
| Seivings skill (`plugin/skills/seivings`) | Measured with skill-creator, 2 rounds. Round 1 (long SKILL.md, 3 tasks): +631 tokens on average, 2x slower. Round 2 (SKILL.md halved; chart and appearance questions go straight to the image; 5 tasks incl. 5 retina screenshots and a 3-page scanned contract): 83,734 vs 91,540 tokens (-8.5%), 39.7 s vs 47.3 s, all factual checks pass in both; biggest savings on the multi-image tasks (-16,340 on 5 screenshots, -10,140 on the contract). Found: text cannot show signatures or stamps, so the skill now sends such questions to that page; round 3 check on the contract: it opened only page 3, caught the missing signatures, 86,945 tokens vs 94,092 without the skill. One run per configuration; differences under ~3,000 tokens are noise. Test cases in `evals/` |
| Chrome extension (`extension/`) | **Works on the real claude.ai** (owner, 2026-12-08, Chrome on Windows): a pasted screenshot became text, after reloading the tab once. 0.1.2 starts itself in open claude.ai tabs on install or update (Chrome's documented method; this test browser cannot check it, the owner verifies), shows what happened at the last paste in its window, and keeps the image for switches, charts, low confidence and sideways text. Not merged yet; not in the Chrome Web Store |
| Look and brand (`DESIGN.md`) | New on the branch (2026-12-08): the web page, teams page and extension popup rebuilt with the design skills the owner asked for (unslop, Impeccable, Vercel's web interface guidelines, logo design). Brass and steel palette, self hosted Archivo font, one rich moment per page (the sift panel), sieve coin mark and extension icons. Logo: the owner chose concept A, the sieve coin (2026-12-08); files in `brand/`. `impeccable detect`: only advisories left (the sieve strip). Web check, extension test and 88 Python tests pass |
| Repos from the owner's 2026-12-10 screenshot | Installed in this session: gstack (core 10 skills; its browser pack could not download here), pstack, the Karpathy guidelines, Matt Pocock's skills. gstack `/review` of everything since 0.2.5 found 3 bugs in the one-click swap (wrong-range delete in plain text boxes when the text was edited; picture pasted on top of text it could not remove; the next screenshot within 30 s left unconverted), fixed with tests in **extension 0.1.6**. Reading the screenshot with Seivings itself (97% fewer tokens) showed an icon read as "凸": a lone CJK character on a Latin page is now dropped (Python and browser, same rule, CJK traps kept; 0 of 15 test images changed). pstack not applied: its core mode targets Cursor's multi-model setup and its principles overlap CLAUDE.md |
| Releases prepared, not published (2026-12-09) | **Extension 0.1.5**: "Use the image instead" now takes the text out and pastes the picture in one click (tested on a stand-in page; the real claude.ai is the owner's check). **Plugin 0.2.6** (with `pyproject.toml` and `__init__.py`): hook runs through `plugin/hooks/run-hook.cmd`, which does nothing if `seivings` is not installed; plugin README; evals moved to `evals/` (PDFs in the plugin folder are held by the directory's validator). Chrome Web Store kit in `extension/store/` (listing, permission reasons, privacy answers, 3 screenshots, promo tile); privacy page `web/privacy.html` |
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
| `web/site.css`, `web/fonts/`, `web/mark.svg`, `DESIGN.md` | Shared look of the web pages and popup; rules for keeping it consistent |

## 04 Changes made

- 0.1.0: CLI, Python API, MCP server, token estimates from Anthropic's formula, verdicts, PDF and .docx, FSL license, CI and PyPI release.
- Real screenshot fixes: glued words, wrong layout mode, faint gray text; monospace detection by fitting word width to letter count.
- Claude engine with OCR fact check and local fallback; RapidOCR as default local engine; column aware reading order; edge based chart detector.
- Claude Code plugin (Read hook) and marketplace; `/seivings:paste` for clipboard screenshots.
- 0.2.0: checkbox, radio and switch detection; security policy, bug form, privacy notes; code, security and cleanup reviews applied.
- Audit fixes: sidebar text no longer lands between a label and its value; Claude engine opt in; slivers no longer take 36 s; absolute README links.
- 0.2.1 (pull request #4, on PyPI): fact check reads every alphabet and flags unreadable scripts; covered languages (`spa`, `fra`, `deu`, `pol` and 16 more) stay on RapidOCR; README states exact language coverage and the missing "¡".

- 0.2.2 (branch): the hook leaves images that a Read deny or ask rule might cover alone (an ask rule was skipped before); approves the read of its own text file; keys repeated reads by content; full version in cache names; one line note (630 to 312 tokens on settings.png). Phone photos turned upright by their EXIF tag; sideways text without one gets `review`.

- 0.2.3 (pull request #6, on PyPI): the hook reads Claude Code's JSON as UTF-8 (on Windows a path with an accent was mangled and the image skipped); piped output is UTF-8 (on Windows `/seivings:paste` garbled Spanish); rule matching accepts Windows path forms. Controls: a switch whose knob OCR reads as a letter is found (Arial); a zero inside a sentence is never a ticked box (Consolas slashed zero). README install commands fixed (the old one used an option that does not exist).

- Design pass (branch, extension 0.1.4): skills installed in this session at the owner's request (superpowers, Matt Pocock's skills, planning-with-files, unslop, impeccable, logo design, canvas design, Vercel web design guidelines); Impeccable's telemetry turned off (it would send design choices to its server). Pages and popup rebuilt from an unslop audit (template look: gray page, system font, blue button, stacked same cards); behavior unchanged except the result now shows token bars.

- 0.2.4 (pull request #7, on PyPI): `seivings -c` (`--copy`) swaps the screenshot on the clipboard for its text in one command, writing Unicode straight to the clipboard (Windows API, pbcopy, wl-copy or xclip), so no console encoding is involved. Text with a `review` or `keep_original` verdict is never copied, so the image stays. README section for claude.ai.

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
| The plugin saves what the command line reports (92%) | In real Claude Code the old hook saved 52%: its own note and Claude Code's line numbers cost tokens. Measure end to end, per API call |
| A redirecting hook slips past Read deny rules | In 2.1.337 deny rules were checked before the hook; ask rules were not, and the old hook skipped them |
| A hook's `updatedInput` alone is enough | In auto mode Claude Code can deny a changed call unless the hook also returns `permissionDecision: allow` |
| A Claude Code hook can swap a pasted image for text | Hooks docs checked 2026-12-07: UserPromptSubmit input has only the prompt text, it cannot replace the prompt (only add context), and `suppressOriginalPrompt` just hides the text from the block message. No hook sees pasted images. `/seivings:paste` stays the way in Claude Code |
| An offscreen extension page has the full chrome.runtime API | It lacks getManifest; the reader crashed before listening and never answered. Register listeners first, use nothing else |
| The OCR's core box gives the text height | It is a shrunk kernel (8 px for 14 px text); sizing switches by it found 13 of 31 images, the full box 31 |
| A dependency patch release changes nothing | RapidOCR 3.10.1 changed a sideways verdict's reason; CI now also runs weekly |
| A Claude API key can be saved as a network secret | Network secrets never apply to api.anthropic.com; only an environment variable works, and only new sessions see it |
| Tests on Linux predict Windows | Windows fonts (Arial, Consolas) broke two control tests and its code page broke the hook and piped output; only a Windows CI run showed it |
| Every misread control needs a wide gap before it | Lost two tightly spaced radio groups ("Size: (*) S ( ) M"); only the digit zero needs the rule |
| The README's `/plugin install ... --marketplace` line works | No such option; verified commands are `claude plugin marketplace add Ismaelnrj/Seivings` and `claude plugin install seivings@seivings` |
| A skill saves tokens on every screenshot | Measured: on one small screenshot it is break-even, because the skill's own instructions cost about what the image would. It pays from the second image, on large images and PDFs, and over long conversations. The plugin hook has no such overhead |
| Green CI on macOS meant the OCR tests ran there | 42 of 90 tests skipped: the test renderer did not search `/System/Library/Fonts`. Fixed; macOS now runs 87 like Windows. Read the skip list, not only the status |
| The plugin reaches web users | claude.ai chat has no hooks, and images pasted into any chat (claude.ai or Claude Code on the web) are never files a hook can see. Web users need conversion before the paste: the clipboard command today, a browser extension later |
| The owner will install Claude Code for the Windows test | They will not; the audience must not need it either |
| Screenshot to text for AI is an empty market | Searched 2026-12-09: several tools exist (local OCR extensions for ChatGPT, web OCR pages, image shrinkers for iPhone and agents, a Mac app that turns annotated screenshots into JSON). None found pastes automatically into claude.ai or decides when to keep the image; that judgment is Seivings' edge |
| Upload and deploy can share one Pages job | 2026-12-09: deploy-pages found no artifact right after the upload in the same job (twice; a rerun then found two). Split into build and deploy jobs, as in GitHub's template; published on the first try. This session cannot open github.io (network policy), so the owner checks the live pages |
| Ctrl+Shift+V can send a screenshot untouched | Tested in Chrome 2026-12-09: Ctrl+Shift+V is paste as plain text and delivers no image at all. The way back to the picture has to be a button in the note |
| Popular skills improve a project just by being installed | The process skills (superpowers, Matt Pocock's, planning-with-files) overlap HANDOFF.md, the tests and CI, and their hooks add context to every session; the design skills changed the result, because the pages had a template look |
| A sieve made of square holes reads as a sieve | The first draft with a slot under the holes read as a keyboard; checked by rendering at 16 to 64 px before showing |
| The test images cover photos | None had an EXIF rotation tag, so sideways phone photos came out as nonsense with `use_text` |

## 06 Next step

Order revised after a second look on 2026-12-05: the Claude engine is opt in, so it no longer gates sharing; a real install on Mac and Windows does, because it has never been tested.

1. Done: release `v0.2.3`, checked on PyPI.
2. Done: Mac and Windows in CI.
3. **Two cheap tests before building for the web** (owner's call, 2026-12-06):
   - Demand (owner, a few days): use the clipboard route in claude.ai on at least 10 real screenshots. Pass: answers as good as with the image (at most 1 worse) and the owner would keep doing it unasked.
   - Feasibility: **passed** (2026-12-06). The same PP-OCRv6 models in headless Chromium with onnxruntime-web 1.31.1 read 98.7% of 863 words on 16 screenshots (English and Spanish, 1x and 2x) against 99.0% for Python RapidOCR, i.e. 99.8% of Python. 0.9 to 2.2 s per screenshot with 4 threads (needs a cross origin isolated page), 2.3 to 5.9 s with 1, models 31 MB, load 1.1 s. Not ported yet: reading order, controls, verdicts, word boxes, paste capture on claude.ai. The test code was not committed (the repository is public and the owner wants copying hard); the owner has a zip of it.
   - If both pass: build a browser extension for claude.ai, which covers both claude.ai chat and Claude Code on the web (claude.ai/code). Premortem in the 2026-12-06 conversation: biggest risk is that subscription users do not care about tokens.
4. **Share it** once 2 and 3 pass, with the local engine: plugin directories, the MCP registry, one post with the measured numbers (76% on settings.png). Build a held out test set from 20 of the owner's own everyday screenshots (nothing private) before asking strangers for theirs. Rethink if fewer than 3 outside people engage within 30 days (a guess, not a measured bar).
5. **Live check of the Claude engine**, in parallel, not a gate (owner approved, about $0.25):
   - The key cannot be a network secret, only an environment variable, and only new sessions see it. Put it in a **separate personal environment** for Seivings, not Default, so sessions on other projects cannot read it.
   - Cap spending with a Console spend limit. Adding $5 of credit caps nothing if the account already holds credit or auto reload is on.
   - The new session runs `SEIVINGS_LIVE=1 pytest -q tests/test_transform.py -k live`, then `python benchmarks/whole_picture.py --run` and `python benchmarks/whole_picture.py --run --model claude-haiku-5-5` (Haiku is the setting that saves money, see README).
   - Keep the engine if it answers at least 9 of 10 visual questions with at most 20% of the image's tokens; otherwise it stays experimental or is cut. Then delete the variable and revoke the key.
6. **Free local improvements**, driven by real screenshots: gray placeholder text in empty fields, phone status bar noise, dashboard card reading order.

**Money plan (advice given 2026-12-06, not yet decided):** nothing to sell until people use it. The paid product to aim for is Seivings Pro: hosted whole picture transforms (Claude engine on Haiku 5.5, usage capped) as a monthly subscription. It runs on the owner's server, so it cannot be copied, and it needs the Claude engine live check (5) first. Side income: commercial licenses for companies that build Seivings into a product they sell (the FSL requires the owner's permission), GitHub Sponsors (small). Money test: offer Pro pre orders once about 100 people use the free tool weekly; build it only if at least 5 pay within 30 days. Biggest risk: Anthropic lowering image token costs or adding its own compression. Note: the FSL lets companies use Seivings internally for free, so licenses alone will not bring money.

**Money plan, revised 2026-12-08 (owner agreed):** two 30 day tests in parallel. Individuals: the free extension on the Chrome Web Store plus a Pro pre-order link where the free version keeps the image; pass at 100 weekly users and 5 pre-orders. Businesses: the owner contacts about 10 teams that send many screenshots to AI (support, QA, agent builders, companies rolling out Claude) with `web/teams.html` (savings calculator) and offers a paid 30 day pilot (setup, tuning on their screenshots, savings report; no pay if it saves less than it costs); pass at 3 serious conversations and 1 paid pilot. Note: the FSL lets companies use Seivings internally for free, so pilots sell setup, tuning, reporting and support; charging for the software itself would need a license change for future versions, decided only if pilots show interest. Open: pilot price and a public contact address (never the owner's personal email unless they say so).

**Contact sheet (2026-12-14, owner asked for it):** `seivings --sheet sheet.png a.png b.png ...` saves one small numbered picture of all the screenshots; the text headers carry the tile numbers. Six test screenshots: sheet ~336 tok plus text ~334, against ~24,686 for the full pictures (formula). Idea came from the owner's other chat, where Claude worked from text plus a contact sheet (about 700 tokens) instead of re-reading six full frames (about 16,000; the six were already charged on arrival). Not measured for answer quality yet: the owner runs the 10 question test (same questions on the full pictures and on text plus sheet; keep if at least 9 of 10 match). Web page and extension only if it passes. Released in 0.2.7.

**Outreach list (2026-12-14):** 21 companies from public sources (agents that send screenshots, AI testing, support AI vendors), given to the owner as a private file, not in this public repository.

**Pricing on the teams page (2026-12-11, owner asked for it):** 30 day pilot €99 plus VAT, free if it saves less than €99, credited to the first month; for teams the calculator shows saving $150 a month or more (the calculator says whether a team qualifies); after the pilot, plans from €49 a month (support, updates, extension for the whole team, monthly savings report). Why not €149: it needs a $250 bar, and the page's own default example ($181) would not qualify. Untested numbers; the first 10 conversations decide. Before the first pilot: build a team savings report (today the extension counts per computer) and register as autónomo.

**Chrome Web Store (2026-12-09):** developer account created; the owner declared the account **non-trader** for now (free extension, no payments or ads; Google shows a trader's address and phone publicly). Switch to trader with a business address once Seivings charges, when the owner registers as self-employed. Next: upload `extension/seivings-extension.zip` and fill the tabs from `extension/store/listing.md`; submit only once the privacy page URL loads. Use a dedicated Seivings email, never the owner's personal one.

**Plan agreed 2026-12-09 (owner):** main bet is the two directories Claude users browse, the Chrome Web Store and Anthropic's plugin directory (submitted by the owner at claude.ai/directory/manage, paid plan, GitHub connected; `claude plugin validate plugin` passes). Two cheap tests in parallel: the 10 company messages, and a 15 second video to creators of Claude tool lists plus one Reddit post once the Store link is live. Then a measured experiment: text plus a half size picture (about 1,050 tokens instead of 2,691 for Full HD) on 10 "where is it / how does it look" questions; keep it if 9 of 10 answers match the full picture. Waiting on the owner: Chrome developer account, merge and Pages.

**Design (2026-12-08):** logo A (sieve coin) chosen; files in `brand/`. Next in the same look: the Chrome Web Store images, made when the owner says go for the Store.

**Recommended next build:** the claude.ai browser extension (Chrome and Edge first), reusing `web/ocr.js` and `web/text.js`: a pasted screenshot becomes text automatically with a small undo, nothing to install but the extension, covering claude.ai chat and Claude Code on the web. First risk to settle: whether the claude.ai message box lets an extension swap a pasted image reliably. Then a share to Seivings flow for phones (Android share target, iPhone Shortcut).

Parked (decide later): a Node based hook so the plugin needs no Python (smaller install); a paste-as-text hotkey for desktop apps; optimizing the skill's description with skill-creator's run_loop; restoring "¡" (proposal reviewed: 1 to 2 days, weak at 14 px text); turning sideways text upright automatically (two extra OCR runs, only when the check fires); a repeatable `claude plugin eval` suite from the headless runs in this session; hosted service and other money ideas (test with pre orders first); shrinking images that cannot become text.
