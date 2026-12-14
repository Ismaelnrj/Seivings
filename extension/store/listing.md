# Chrome Web Store listing

Everything the Developer Dashboard asks for, ready to paste. Check each field against the live dashboard; Google changes the forms.

## Package

`extension/seivings-extension.zip`, built with `python extension/build.py` (version 0.1.6, from `extension/manifest.json`).

## Store listing tab

- **Name** (from the manifest): Seivings
- **Summary** (from the manifest, 132 characters at most): Screenshots you paste into Claude become compact text: far fewer tokens, read on your own computer.
- **Category:** Productivity, Tools (pick the closest one the dashboard offers)
- **Language:** English
- **Description:**

> Longer Claude chats before you hit your limit: paste screenshots as text, automatically.
>
> Every screenshot you paste into Claude is read as a picture, and a picture costs a lot: about 1,200 to 4,800 tokens each time Claude reads it. Most screenshots are just words, and the words alone cost about 100 to 400.
>
> Seivings reads the words on your own computer the moment you paste a screenshot into claude.ai, and puts the text in the message box instead. On everyday screenshots that is 74% to 84% fewer tokens in our tests, which means longer chats before you reach your usage limit, or a smaller bill if you pay per token.
>
> It knows when not to. When a screenshot holds a chart, switches whose state matters, or text it cannot read with confidence, it pastes the picture as usual. And when you need Claude to see the picture anyway, one click on "Use the image instead" swaps the text for the original.
>
> Private by design: the reading happens inside the extension, on your computer. Your screenshots and their text are never sent anywhere. No account, no analytics, no ads.
>
> How to use it: install, open claude.ai, paste a screenshot (Ctrl+V). That's it. Click the extension's icon to switch it off or see how many tokens it has saved.
>
> Free. Source code: https://github.com/Ismaelnrj/Seivings

- **Icon:** `extension/dist/icons/128.png` (built; 96 px artwork with 16 px clear space, as the Store asks)
- **Screenshots** (1280 × 800): `extension/store/screenshot-1.png` to `screenshot-3.png`
- **Small promo tile** (440 × 280): `extension/store/promo-small.png`
- **Official URL / homepage:** https://ismaelnrj.github.io/Seivings/
- **Support URL:** https://github.com/Ismaelnrj/Seivings/issues

## Privacy practices tab

- **Single purpose:** Turn screenshots that the user pastes into claude.ai into compact text, read on the user's computer, so Claude uses fewer tokens.
- **Permission justifications:**
  - `offscreen`: the text reading runs in an offscreen document, because it needs WebAssembly workers that a service worker cannot start.
  - `storage`: keeps the on/off setting, the count of converted screenshots and tokens saved, and a one line record of the last paste (no screenshot content), all on the user's computer.
  - `scripting`: starts Seivings in claude.ai tabs that were already open when the extension was installed or updated, so the user does not have to reload them.
  - Host permission `https://claude.ai/*`: catches the screenshot pasted into claude.ai's message box and inserts the text there. It runs on no other site.
- **Remote code:** No. All code and the reading models are in the package.
- **Data usage:** collects none of the listed categories. The screenshot and its text are processed on the device and never transmitted. Certify: not sold to third parties; not used or transferred for purposes unrelated to the single purpose; not used to determine creditworthiness or for lending.
- **Privacy policy URL:** https://ismaelnrj.github.io/Seivings/privacy.html (live once GitHub Pages is on)

## Distribution tab

- **Visibility:** Public
- **Regions:** All regions
