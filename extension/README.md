# Seivings for Chrome

Screenshots you paste into claude.ai (chat, or Claude Code on the web) become
compact text, read on your own computer, when Seivings judges the text good
enough. Otherwise the image is pasted as usual. Nothing is uploaded anywhere
but to Claude, as before.

## Try it (before it is in the Chrome Web Store)

1. Unzip `seivings-extension.zip` into a folder you keep.
2. Open `chrome://extensions`, turn on **Developer mode** (top right), click
   **Load unpacked** and choose that folder.
3. Reload any claude.ai tab that was already open (F5): Chrome only adds an
   extension to pages opened after it was installed. A note says Seivings is on.
4. Take a screenshot (Windows: Win+Shift+S; Mac: Cmd+Ctrl+Shift+4) and press
   Ctrl+V (Cmd+V) in the message box.

If nothing happens, click the extension's icon: **Last paste on claude.ai**
says what it saw and why it did or did not convert.

A small note in the corner says how many tokens it saved. **Use the image
instead** brings the picture back in one click: it takes the text out (what you
typed stays) and pastes the screenshot. If claude.ai does not let it, the note
says which keys finish the job (Ctrl+Z, Ctrl+V).
The extension's icon has an on/off switch and a running total.

## How it works

| File | Role |
|---|---|
| `content.js` | On claude.ai: catches a pasted screenshot, puts its text in the message box, or the image when the text would lose something |
| `background.js` | Opens the hidden reader page and passes screenshots to it |
| `offscreen.html`, `offscreen.js` | The reader: `web/ocr.js` and `web/text.js`, the same engine as the web page |
| `popup.html`, `popup.js` | On/off switch and tokens saved |
| `build.py` | Builds `dist/` (load it unpacked) and the zip |
| `test.cjs` | Loads the extension in Chromium and pastes into a stand-in for claude.ai's message box |

It keeps the image, rather than passing text, when the screenshot shows
switches or checkboxes (their state is not read in the browser yet), charts or
pictures, low confidence, or sideways text.
