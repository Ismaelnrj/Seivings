---
description: Paste the screenshot on your clipboard as compact text instead of an image (uses far fewer tokens)
argument-hint: "[what you want Claude to do with it]"
allowed-tools: Bash(seivings:*)
---

The user copied a screenshot and wants you to work from this text version of it, made by Seivings, instead of the image. The line starting with "clipboard |" summarizes the conversion and any "note:" lines follow it; a review or keep_original verdict means the text may be incomplete, so say so if it matters. If the output is an error (for example no image on the clipboard), tell the user and stop.

!`seivings --clipboard 2>&1`

$ARGUMENTS
