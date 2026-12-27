---
name: create-desktop-mcp
description: Add an MCP server that runs on the desktop (ssh alias `desktop`) and is used from this laptop, so the laptop only sends requests and stores no secrets. Picks the route - a remote HTTP server directly, the Docker MCP gateway for catalog servers, or ssh stdio with a secrets file on the desktop for anything else - then registers it and checks that it answers. Use when the user says "/create-desktop-mcp", "add an MCP on the desktop", or names an MCP server to add while the laptop is short on RAM.
---

# Create a desktop MCP

MCP servers that run code or store tokens belong on the desktop. The laptop keeps one-line entries that
open an ssh pipe. Write nothing secret to the laptop's MCP configuration.

The ssh alias is `desktop`. If the user's alias differs, use theirs everywhere below.

## Step 0: check the desktop

```bash
ssh -o BatchMode=yes -o ConnectTimeout=6 desktop true && echo up
ssh desktop 'command -v mcp-desktop-run'
claude mcp list
```

- If the desktop does not answer, stop and say so. Do not edit anything.
- If the helper is missing, ask the user to install `bin/mcp-desktop-run` from this repository on the desktop.
- Leave existing entries alone. If the name is taken, ask before replacing it.

## Step 1: pick the route

| The server is | Route | Runs on |
| --- | --- | --- |
| A remote URL (HTTP/SSE) | **A**: add it on the laptop | the provider's servers |
| In the Docker MCP catalog | **B**: add it behind the gateway | desktop, in a container |
| A command (`npx`, `uvx`, a script, a binary) | **C**: ssh stdio plus a secrets file | desktop |

Check B before C. The `docker mcp` CLI changes between releases, so read `--help` on the desktop before using
a flag from memory. Tell the user in one line which route you chose and why.

### A: remote HTTP server

```bash
claude mcp add --scope user --transport http <name> <url>
```

The user signs in through `/mcp`. Tell them that the login is then stored on the laptop. If they do not want
that, use route C with a stdio-to-HTTP bridge on the desktop.

### B: catalog server behind the gateway

One laptop entry serves every catalog server. If it is missing, add it once:

```bash
claude mcp add --scope user docker-gateway -- ssh -T -o BatchMode=yes desktop 'docker mcp gateway run'
```

1. Find the server:

   ```bash
   ssh desktop 'docker mcp catalog list'
   ssh desktop 'docker mcp catalog show <catalog-reference>'
   ```

2. Add it to the profile the gateway uses. Read
   `ssh desktop 'docker mcp profile server add --help'` for the reference format.
3. By default the gateway reads secrets through Docker Desktop. If a secret or OAuth command cannot reach its
   socket, Docker Desktop is probably not running on the desktop. Ask before starting it.
4. The user sets a secret themselves, never in the chat. The command reads the value from stdin:
   `! ssh -t desktop 'docker mcp secret set <NAME>'`
5. For OAuth, the user runs `! ssh -t desktop 'docker mcp oauth authorize <app>'`. The browser step may have to
   be finished on the desktop.
6. Reconnect the gateway entry in `/mcp`.

### C: any other command, over ssh

1. If it needs secrets, the **user** creates the file. You never see the values:

   ```
   ! ssh -t desktop 'umask 077; mkdir -p ~/.config/mcp-desktop; cat > ~/.config/mcp-desktop/<name>.env'
   ```

   They type `KEY=value` lines and press Ctrl-D. This replaces an existing file, so check that there is none first.
   bash reads the file, so values with spaces, `$`, `;` or quotes need single quotes around them.

2. Test the handshake before registering. The server must answer `initialize` on stdout:

   ```bash
   INIT='{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"test","version":"0"}}}'
   (echo "$INIT"; sleep 8) | timeout 25 ssh -T -o BatchMode=yes desktop 'mcp-desktop-run <name> -- <command...>' | head -c 400
   ```

   If there is no answer, read stderr and fix the desktop side first. A first `npx` or `uvx` run may need longer to
   download packages. Do not register a server that does not answer.

3. Register it:

   ```bash
   claude mcp add --scope user <name> -- ssh -T -o BatchMode=yes desktop 'mcp-desktop-run <name> -- <command...>'
   ```

   Keep the whole remote command in one pair of single quotes. The desktop's login shell parses it, and that may
   be fish or zsh.

## Step 2: prove it

```bash
claude mcp get <name>      # expect: Connected
```

Then call one harmless, read-only tool of the server. "Connected" does not prove that its credentials work. If the
call fails on a missing secret, name the secret and say that it belongs on the desktop.

## Step 3: report

Say which route you used, where the server runs, where its secret lives, and how to remove it:
`claude mcp remove <name> --scope user`, plus `~/.config/mcp-desktop/<name>.env` on the desktop (C) or the profile
entry and `docker mcp secret rm` (B).

## Never

- Print, log or copy a secret, or read a `.env` file on the desktop.
- Put a token in the laptop's MCP configuration for route B or C.
- Start or stop Docker Desktop, or touch another container, without asking.
