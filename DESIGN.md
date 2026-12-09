# Seivings design

The look of the web page (`web/index.html`), the teams page (`web/teams.html`) and the Chrome extension popup (`extension/popup.html`). Shared styles live in `web/site.css`.

## Direction

- **Product.** Seivings turns screenshots into compact text on your own device, so Claude reads them for a fraction of the tokens, and keeps the image when the text would lose something.
- **Character.** Exact, thrifty, plainspoken.
- **World.** The assay bench: brass test sieves and stainless mesh. The name is sieve plus savings.
- **Moment.** The sift: a dark steel panel where the image's tokens are a full steel bar and the text's tokens a short brass bar. It is the only rich element on a page.
- **Signature.** The sieve rule: a strip of small square holes between the before and after figures. It appears only where something is sifted, nowhere else.

## Mark

A brass coin whose square hole is a sieve of 3 by 3 square holes (`web/mark.svg`). Drawn on a 32 unit grid (holes 4 units, 2 unit bars) so it lands on whole pixels at 16 px. The extension icons are drawn from the same geometry in `extension/build.py`. The owner chose it (concept A of three) on 2026-12-08. Logo files for every use are in `brand/`.

## Tokens

| Role | Light | Dark |
| --- | --- | --- |
| Ground (page) | `#eef1f0` | `#0f1413` |
| Surface (cards, tool) | `#fbfcfb` | `#161c1b` |
| Raised (hover, code) | `#e4e8e6` | `#1f2726` |
| Ink (primary text) | `#141a1a` | `#e9eeec` |
| Ink 2 (secondary) | `#47524f` | `#a9b3b0` |
| Ink 3 (muted, meta) | `#5f6a66` | `#87918e` |
| Brass (accent fill) | `#c99a35` | `#d4a63f` |
| Brass ink (accent as text) | `#7a5a12` | `#e0b958` |
| Panel (the sift) | `#1a2221` | `#0a0e0d` |

All text pairs meet 4.5:1 (checked when the palette was set). Hairlines are the ink at 12% (10% dark).

- **Accent use.** Brass marks the primary action, the text side of a result and the mark. One primary button per view; when a result shows, Copy text is primary and Choose steps back.
- **Type.** Archivo (variable width and weight, SIL OFL, self hosted in `web/fonts/` so the page makes no third party requests). Headings at width 112% and weight 560, body at 100% and 400. Figures use tabular numbers. Monospace only for the converted text itself.
- **Spacing.** A 4 px grid. Sections 96 px apart on desktop, 64 px on phones.
- **Radius.** Controls 8 to 10, cards and panels 14 to 16, keycaps 5.
- **Motion.** One curve, `cubic-bezier(0.22, 1, 0.36, 1)`. The only entrance is the text bar shrinking to its share when a result appears. Reduced motion turns it off.
- **Icons.** Line icons, 1.5 stroke, in the muted ink. No emoji.
- **Copy.** Sentence case, no exclamation marks, no hype words, no claim that is not measured (see the working rules in `CLAUDE.md`).

## How it was made

With the design skills the owner asked for: unslop (audit against its signs, the five line direction, the nine passes), Impeccable (its craft floor and `impeccable detect`), Vercel's web interface guidelines, and the logo design skill for the mark concepts.
