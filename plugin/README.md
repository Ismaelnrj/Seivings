# Seivings for Claude Code

When Claude reads a screenshot, a scanned PDF or a Word file in your project, Seivings hands it compact text instead of the image, so the file costs far fewer tokens (74% to 84% fewer on everyday screenshots in our tests). When text would lose something, such as a chart, switches whose state matters, a signature or low confidence, Claude gets the image as usual.

## Install

```bash
claude plugin marketplace add Ismaelnrj/Seivings
claude plugin install seivings@seivings
```

## What you need

The plugin uses the free `seivings` command, which does the reading on your computer:

```bash
pipx install seivings
```

It is about 430 MB because it includes the reading models. Without it, the plugin does nothing and Claude reads images as usual.

## What it contains

- **A hook before Claude reads a file** (`hooks/hooks.json`, `hooks/run-hook.cmd`). It runs `seivings-hook` from the `seivings` package when that is installed. For an image, PDF or .docx file, the hook converts it on your computer and points Claude to a text file with the result, with a one line note on what was saved. Reading the same path again shows the original image. It respects your permission settings: files covered by a Read deny or ask rule are left alone.
- **A skill** (`skills/seivings`) that tells Claude when to use Seivings and when to look at the image itself (questions about how something looks, charts, signatures).
- **A command**, `/seivings:paste`, that turns the screenshot on your clipboard into text.

## What it sends and stores

Nothing is sent anywhere: the reading runs on your computer, with no network requests. The text versions are cached on your computer (under your cache folder, keyed by the file's content) so a screenshot is read once. The `seivings` command has an experimental Claude engine that is off by default; it is only used if you turn it on yourself with your own API key.

Privacy: https://ismaelnrj.github.io/Seivings/privacy.html. Source and license (FSL-1.1-ALv2): https://github.com/Ismaelnrj/Seivings
