# remote-dockerd

![A small machine running docker ps, connected by one SSH connection to a larger machine full of containers](assets/banner.png)

Run Docker commands on one machine and the containers on another, over SSH.

- The **client** is the machine you work on. It keeps only the `docker` command, so a weak laptop is enough.
- The **remote** is any Linux machine you can reach over SSH: a desktop at home, a home server, a VPS, or a cloud GPU instance. It runs
  the engine, the builds and the containers.

It started from a setup in daily use: a laptop with 7 GB of RAM, a Linux desktop, rootful Docker and Tailscale. The guides also
cover [other machines, engines, networks and firewalls](#choose-your-setup). Each guide says what was tested and what comes from
documentation only.

```text
 CLIENT (no daemon)                                REMOTE
┌──────────────────────────┐                     ┌─────────────────────────────────┐
│ docker / compose / buildx│                     │ sshd                            │
│   context "remote"       │                     │  ├─ docker system dial-stdio    │
│                          │   one shared SSH    │  │    └─ dockerd (unix socket)  │
│ MCP client               ├─────────────────────┤  │         └─ builds, containers│
│   ssh -T remote ...      │   connection        │  └─ mcp-with-env <name>         │
│                          │                     │       └─ MCP server + secrets   │
│ zram, cache-cleanup      │                     │                                 │
└──────────────────────────┘                     │ No Docker TCP port (2375/2376)  │
                                                 └─────────────────────────────────┘
```

**What it costs:** the remote must be running and reachable, a cloud remote costs money while it runs, and bind mounts and published ports refer to the remote.
Read [pitfalls](docs/pitfalls.md) before moving a project over.

**Security in one sentence:** with a normal Docker installation, the client's SSH key is equivalent to root on the remote.
See [securing the remote](docs/securing-the-remote.md), or use a [rootless engine](docs/engines.md).

## Set it up with an AI agent

Paste this into any AI agent that can run commands on the machine you work on (the client):

```text
Set up remote-dockerd on my machines. Read https://raw.githubusercontent.com/mertemr/remote-dockerd/main/INSTALL.md and follow it. First inspect both machines read-only, then show me what you found, what is missing and what you recommend. Ask me before changing anything.
```

Or start one from the terminal by putting the text in quotes, for example `claude "Set up remote-dockerd ..."` or `codex "..."`.

The agent checks RAM, disk, Docker, SSH, firewall and network on both machines, tells you whether the setup is worth it, and asks about
whatever is missing. [INSTALL.md](INSTALL.md) tells it to change nothing until you approve a plan. That is an instruction, not a
technical barrier, so keep your agent's own permission prompts on. The inspection output goes to your AI provider;
[bin/inspect](bin/inspect) leaves out addresses, user names and host names.

## Choose your setup

The parts are independent. The first option in each row is what the original setup uses, and the quick start follows it.

| Part | Options | Guide |
| --- | --- | --- |
| Remote | desktop, home server, VPS, cloud instance, with or without a GPU | [cloud](docs/cloud.md), [GPU](docs/engines.md#gpu) |
| Container engine | rootful Docker, rootless Docker, rootless Podman | [engines](docs/engines.md) |
| Route to the remote | Tailscale, Headscale, WireGuard, ZeroTier, Cloudflare Tunnel, AWS Session Manager, jump host, LAN only, or anything else that reaches its SSH port | [access](docs/access.md) |
| Firewall on the remote | ufw, firewalld, plain nftables, plus the cloud provider's firewall | [firewalls](docs/firewalls.md) |

Safest combination: a rootless engine under its own account, key-only SSH, and a firewall that accepts SSH only from the
private network.

## Quick start

To do it by hand, get the files on both machines:

```bash
git clone https://github.com/mertemr/remote-dockerd.git
```

You need Docker on the remote, the Docker CLI on the client (with the Compose and Buildx plugins if you use them),
and [Tailscale](https://tailscale.com/kb/1017/install) or [another route](docs/access.md) between them. The remote user must be
able to run `docker ps` without sudo. For rootless Docker or Podman, do step 1 and then follow [engines](docs/engines.md).

1. **Client: SSH.** Create a key if you have none, and give it a passphrase. Then add
   [examples/client/ssh_config](examples/client/ssh_config) to `~/.ssh/config` and replace the placeholders.

   ```bash
   ssh-keygen -t ed25519
   mkdir -p -m 700 ~/.ssh/cm
   ssh-copy-id -i ~/.ssh/id_ed25519.pub remote
   ssh remote docker ps
   ```

2. **Client: Docker context.**

   ```bash
   docker context create remote --docker host=ssh://remote
   docker context use remote
   docker info --format '{{.Name}}'    # prints the remote's name
   ```

3. **Client: turn off the local daemon**, if there is one. The socket matters too, because it can start the service
   again. This stops containers running on the client.

   ```bash
   sudo systemctl disable --now docker.service docker.socket
   ```

4. **Remote: secure it** *(recommended)*. Follow [docs/securing-the-remote.md](docs/securing-the-remote.md) in order: key-only SSH, SSH only
   through the private network, and container ports on loopback. It includes the steps that keep you from locking yourself out.

To go back to a local daemon, run `docker context use default` and start the local service.

## What is here

| Path | Machine | Purpose |
| --- | --- | --- |
| [docs/securing-the-remote.md](docs/securing-the-remote.md) | both | Threat model, key-only sshd, restricted keys |
| [docs/engines.md](docs/engines.md) | both | Rootful Docker, rootless Docker, rootless Podman |
| [docs/access.md](docs/access.md) | both | Tailscale and its alternatives |
| [docs/mcp.md](docs/mcp.md) | both | Running MCP servers on the remote, with examples |
| [docs/cloud.md](docs/cloud.md) | remote | VPS and cloud instances: network, cost, disks, credentials |
| [docs/firewalls.md](docs/firewalls.md) | remote | ufw, firewalld, nftables, published ports |
| [docs/pitfalls.md](docs/pitfalls.md) | both | What behaves differently with a remote daemon |
| [examples/client/](examples/client/) | client | SSH config, access variants, WireGuard, zram, cleanup timer |
| [examples/remote/](examples/remote/) | remote | sshd drop-in, `daemon.json`, WireGuard, nftables |
| [INSTALL.md](INSTALL.md) | both | Setup instructions for AI agents |
| [bin/inspect](bin/inspect) | both | Read-only report about a machine |
| [bin/mcp-with-env](bin/mcp-with-env) | remote | Runs an MCP server with only its own secrets |
| [bin/cache-cleanup](bin/cache-cleanup) | client | Trims large developer caches; dry run by default |
| [skills/create-remote-mcp/](skills/create-remote-mcp/SKILL.md) | client | Claude Code skill that adds MCP servers this way |

## Optional parts

### MCP servers on the remote

Your agent can stay on a weak client while its MCP servers run on the remote. MCP servers that use stdio work over SSH, which
saves the client's memory and keeps tokens off its disk. Install
[bin/mcp-with-env](bin/mcp-with-env) in a directory on the remote's `PATH`, then on the client:

```bash
claude mcp add --scope user NAME -- ssh -T -o BatchMode=yes remote 'mcp-with-env NAME -- COMMAND'
```

For example, this runs a browser on the remote and lets the agent on the client control it:

```bash
claude mcp add --scope user playwright -- ssh -T -o BatchMode=yes remote 'mcp-with-env playwright -- npx -y @playwright/mcp@latest --headless'
```

See [MCP servers on the remote](docs/mcp.md) for what to move, other clients and what behaves differently.

Secrets go in `~/.config/mcp-with-env/NAME.env` on the remote, with mode 600. To use the skill, copy
`skills/create-remote-mcp` to `~/.claude/skills/`.

### Clean up caches

```bash
bin/cache-cleanup             # only lists what it would do
bin/cache-cleanup --delete    # does it
```

It covers uv, npm, pnpm, pip, yay, thumbnails and three browsers. `--help` lists the limits and the options that remove
more. The [timer](examples/client/cache-cleanup.timer) runs its [service](examples/client/cache-cleanup.service) weekly
**with `--delete`**, so read a dry run first. It expects the script in `~/.local/bin`.

```bash
cp examples/client/cache-cleanup.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now cache-cleanup.timer
```

### Memory

[zram-generator.conf](examples/client/zram-generator.conf) adds compressed swap in RAM, as large as the RAM itself. That is
the maximum amount of data it can hold, not memory reserved in advance. [99-zram.conf](examples/client/99-zram.conf) sets
`vm.swappiness` to 80. The kernel documentation says
[values above 100 can be considered](https://docs.kernel.org/admin-guide/sysctl/vm.html#swappiness) for swap in memory,
so a higher value may suit you better.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| `Cannot connect to the Docker daemon at unix:///var/run/docker.sock` | The local context is active: `docker context use remote` |
| The wrong daemon answers | `docker context show` and `echo $DOCKER_HOST`; the variable wins |
| `error during connect ... exit status 255` | SSH failed. Its real message is at the end of the line; try `ssh remote true` |
| `Permission denied (publickey)` | `ssh -v -S none remote`; is the key in the remote's `~/.ssh/authorized_keys`? |
| `permission denied` on `docker.sock` | The remote user is not in the `docker` group, or the connection predates it: `ssh -O exit remote` |
| `docker: command not found` through SSH | Remote `PATH`: `ssh remote 'command -v docker'` |
| Commands hang after suspend | `ssh -O exit remote` |
| Every command is slow | `ssh -O check remote` should print `Master running` |
| Container files are missing | [Bind mounts use the remote's files](docs/pitfalls.md#bind-mounts-use-the-remotes-files) |
| `localhost:PORT` does not answer | [Published ports open on the remote](docs/pitfalls.md#published-ports-open-on-the-remote) |

## Speed

On the reference client, one `docker ps` over the shared connection took 0.13 s. This is a single measurement, not a
benchmark. Your network decides the result.

## License

[MIT](LICENSE)
