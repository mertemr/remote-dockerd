---
name: create-remote-mcp
description: Add an MCP server that runs on the remote machine (ssh alias `remote`) and is used from this one, so the client only sends requests and stores no secrets. Picks the route - a hosted HTTP server directly, the Docker MCP gateway for catalog servers, or ssh stdio with a secrets file on the remote for anything else - then registers it and checks that it answers. Use when the user says "/create-remote-mcp", "add an MCP on the remote", or names an MCP server to add while the client is short on RAM.
---

# Create an MCP server on the remote

MCP servers that run code or store tokens belong on the remote. The client keeps one-line entries that
open an ssh pipe. Write nothing secret to the client's MCP configuration.

The ssh alias is `remote`. If the user's alias differs, use theirs everywhere below.

## Step 0: check the remote

```bash
ssh -o BatchMode=yes -o ConnectTimeout=6 remote true && echo up
ssh remote 'command -v mcp-with-env'
claude mcp list
```

- If the remote does not answer, stop and say so. Do not edit anything.
- If the helper is missing, ask the user to install `bin/mcp-with-env` from this repository on the remote.
- Leave existing entries alone. If the name is taken, ask before replacing it.

## Step 1: pick the route

| The server is | Route | Runs on |
| --- | --- | --- |
| A remote URL (HTTP/SSE) | **A**: add it on the client | the provider's servers |
| In the Docker MCP catalog | **B**: add it behind the gateway | remote, in a container |
| A command (`npx`, `uvx`, a script, a binary) | **C**: ssh stdio plus a secrets file | remote |

Check B before C. The `docker mcp` CLI changes between releases, so read `--help` on the remote before using
a flag from memory. Tell the user in one line which route you chose and why.

### A: remote HTTP server

```bash
claude mcp add --scope user --transport http <name> <url>
```

The user signs in through `/mcp`. Tell them that the login is then stored on the client. If they do not want
that, use route C with a stdio-to-HTTP bridge on the remote.

### B: catalog server behind the gateway

One client entry serves every catalog server. If it is missing, add it once:

```bash
claude mcp add --scope user docker-gateway -- ssh -T -o BatchMode=yes remote 'docker mcp gateway run'
```

1. Find the server:

   ```bash
   ssh remote 'docker mcp catalog list'
   ssh remote 'docker mcp catalog show <catalog-reference>'
   ```

2. Add it to the profile the gateway uses. Read
   `ssh remote 'docker mcp profile server add --help'` for the reference format.
3. By default the gateway reads secrets through Docker Desktop. If a secret or OAuth command cannot reach its
   socket, Docker Desktop is probably not running on the remote. Ask before starting it.
4. The user sets a secret themselves, never in the chat. The command reads the value from stdin:
   `! ssh -t remote 'docker mcp secret set <NAME>'`
5. For OAuth, the user runs `! ssh -t remote 'docker mcp oauth authorize <app>'`. The browser step may have to
   be finished on the remote.
6. Reconnect the gateway entry in `/mcp`.

### C: any other command, over ssh

1. If it needs secrets, the **user** creates the file. You never see the values:

   ```
   ! ssh -t remote 'umask 077; mkdir -p ~/.config/mcp-with-env; cat > ~/.config/mcp-with-env/<name>.env'
   ```

   They type `KEY=value` lines and press Ctrl-D. This replaces an existing file, so check that there is none first.
   bash reads the file, so values with spaces, `$`, `;` or quotes need single quotes around them.

2. Test the handshake before registering. The server must answer `initialize` on stdout:

   ```bash
   INIT='{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"test","version":"0"}}}'
   (echo "$INIT"; sleep 8) | timeout 25 ssh -T -o BatchMode=yes remote 'mcp-with-env <name> -- <command...>' | head -c 400
   ```

   If there is no answer, read stderr and fix the remote side first. A first `npx` or `uvx` run may need longer to
   download packages. Do not register a server that does not answer.

3. Register it:

   ```bash
   claude mcp add --scope user <name> -- ssh -T -o BatchMode=yes remote 'mcp-with-env <name> -- <command...>'
   ```

   Keep the whole remote command in one pair of single quotes. The remote's login shell parses it, and that may
   be fish or zsh.

## Step 2: prove it

```bash
claude mcp get <name>      # expect: Connected
```

Then call one harmless, read-only tool of the server. "Connected" does not prove that its credentials work. If the
call fails on a missing secret, name the secret and say that it belongs on the remote.

## Step 3: report

Say which route you used, where the server runs, where its secret lives, and how to remove it:
`claude mcp remove <name> --scope user`, plus `~/.config/mcp-with-env/<name>.env` on the remote (C) or the profile
entry and `docker mcp secret rm` (B).

## Never

- Print, log or copy a secret, or read a `.env` file on the remote.
- Put a token in the client's MCP configuration for route B or C.
- Start or stop Docker Desktop, or touch another container, without asking.
