# Security policy

## Reporting a problem

Please do not open a public issue for a security problem. Report it privately through GitHub: open the repository's **Security** tab and choose **Report a vulnerability**. You will get an answer as soon as possible, and credit in the fix if you want it.

Only the latest release receives fixes.

## What Seivings touches

- **Files**: only the files you pass to it. The Claude Code plugin only converts images inside the current project folder. The MCP server only opens image, PDF and .docx files.
- **Network**: none, unless you use the `claude` engine, which sends the image to the Anthropic API with your own API key.
- **Data**: Seivings has no servers and collects nothing. Its author never sees your files, your keys or how you use it.
