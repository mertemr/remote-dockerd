# MCP servers on the remote

An MCP server that uses stdio is a normal program: its client starts it and talks to it through stdin and stdout. SSH
carries both, so the server can run on the remote while your agent runs on the client. The client keeps one small `ssh`
process per server. The Node.js or Python process, any browser it opens, and its tokens stay on the remote.

Any [route to the remote](access.md) works. This part does not need Docker unless the MCP server itself does.

## What to move

| Server | Run it on |
| --- | --- |
| Starts a browser, a container or a large runtime | the remote; this saves the most memory |
| Holds an API token | the remote, so that the token is not on the client |
| Works on files or programs that exist only on the client | the client |
| Is already hosted (you add it by URL) | neither; add the URL on the client |

## Example: a browser

[Playwright MCP](https://github.com/microsoft/playwright-mcp) opens a real browser, which is a lot for a small laptop.

1. On the remote, install Node.js, a browser that Playwright MCP supports, and [bin/mcp-with-env](../bin/mcp-with-env) in a
   directory on the `PATH`. Check from the client that SSH finds them:

   ```bash
   ssh remote 'command -v npx mcp-with-env'
   ```

2. On the client, register the server. For Claude Code:

   ```bash
   claude mcp add --scope user playwright -- ssh -T -o BatchMode=yes remote 'mcp-with-env playwright -- npx -y @playwright/mcp@latest --headless'
   ```

   For clients that use an `mcpServers` JSON file:

   ```json
   {
     "mcpServers": {
       "playwright": {
         "command": "ssh",
         "args": ["-T", "-o", "BatchMode=yes", "remote", "mcp-with-env playwright -- npx -y @playwright/mcp@latest --headless"]
       }
     }
   }
   ```

This server needs no secrets, so `mcp-with-env` prints a note about the missing file and starts it anyway.

## Example: a server with a token

Create the file on the remote. Type `KEY=value` lines, then press Ctrl-D. This replaces an existing file with that name.

```bash
ssh -t remote 'umask 077; mkdir -p ~/.config/mcp-with-env; cat > ~/.config/mcp-with-env/NAME.env'
```

Then register it with the same `NAME`:

```bash
claude mcp add --scope user NAME -- ssh -T -o BatchMode=yes remote 'mcp-with-env NAME -- COMMAND'
```

bash reads the file, so put single quotes around values that contain spaces, `$`, `;` or quotes.

## What behaves differently

- **`localhost` is the remote.** A browser there opens the remote's `localhost:3000`. That is what you want for containers on the
  remote, but it does not reach a development server on the client.
- **Files are the remote's.** Screenshots and downloads are saved there, and paths from the client do not exist.
- **No remote, no server.** If the connection drops, reconnect the server in your MCP client.
- **Nothing can ask for a password.** `BatchMode=yes` makes SSH fail instead, so load a key with a passphrase into `ssh-agent` first.
- **stdout must stay clean.** If the remote's shell startup files print text, the MCP connection breaks. Print only in
  interactive shells.

## What was tested

The Playwright example was **not** run. Its package name and `--headless` option come from the Playwright MCP documentation.
