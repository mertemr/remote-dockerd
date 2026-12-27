# remote-dockerd

![A laptop running docker ps, connected by one SSH connection to a desktop full of containers](assets/banner.png)

Use Docker from a weak laptop without running Docker on it. The laptop keeps only the `docker` command.
A desktop you own runs the daemon, the builds and the containers, and the two talk over SSH.

It started from a setup in daily use: a laptop with 7 GB of RAM, a Linux desktop, rootful Docker and Tailscale. The guides also
cover [other engines, networks and firewalls](#choose-your-setup). Each guide says what was tested and what comes from
documentation only.

```text
 LAPTOP (no daemon)                                DESKTOP
┌──────────────────────────┐                     ┌─────────────────────────────────┐
│ docker / compose / buildx│                     │ sshd                            │
│   context "desktop"      │                     │  ├─ docker system dial-stdio    │
│                          │   one shared SSH    │  │    └─ dockerd (unix socket)  │
│ MCP client               ├─────────────────────┤  │         └─ builds, containers│
│   ssh -T desktop ...     │   connection over   │  └─ mcp-desktop-run <name>      │
│                          │   a private network │       └─ MCP server + secrets   │
│ zram, cache-cleanup      │                     │                                 │
└──────────────────────────┘                     │ No Docker TCP port (2375/2376)  │
                                                 └─────────────────────────────────┘
```

**What it costs:** the desktop must be on and reachable, and bind mounts and published ports refer to the desktop.
Read [pitfalls](docs/pitfalls.md) before moving a project over.

**Security in one sentence:** with a normal Docker installation, the laptop's SSH key is equivalent to root on the desktop.
See [securing the desktop](docs/securing-the-desktop.md), or use a [rootless engine](docs/engines.md).

## Set it up with an AI agent

Paste this into any AI agent that can run commands on your **laptop**:

```text
Set up remote-dockerd on my machines. Read https://raw.githubusercontent.com/mertemr/remote-dockerd/main/INSTALL.md and follow it. First inspect both machines read-only, then show me what you found, what is missing and what you recommend. Ask me before changing anything.
```

Or start one from the terminal by putting the text in quotes, for example `claude "Set up remote-dockerd ..."` or `codex "..."`.

The agent checks RAM, disk, Docker, SSH, firewall and network on both machines, tells you whether the setup is worth it, and asks about
whatever is missing. [INSTALL.md](INSTALL.md) tells it to change nothing until you approve a plan. That is an instruction, not a
technical barrier, so keep your agent's own permission prompts on. The inspection output goes to your AI provider;
[bin/inspect](bin/inspect) leaves out addresses, user names and host names.

## Choose your setup

The parts are independent. The first option in each row is the original setup and the one the quick start uses.

| Part | Options | Guide |
| --- | --- | --- |
| Container engine | rootful Docker, rootless Docker, rootless Podman | [engines](docs/engines.md) |
| Route to the desktop | Tailscale, Headscale, WireGuard, ZeroTier, Cloudflare Tunnel, jump host, LAN only | [access](docs/access.md) |
| Firewall on the desktop | ufw, firewalld, plain nftables | [firewalls](docs/firewalls.md) |

Safest combination: a rootless engine under its own account, key-only SSH, and a firewall that accepts SSH only from the
private network.

## Quick start

To do it by hand, get the files on both machines:

```bash
git clone https://github.com/mertemr/remote-dockerd.git
```

You need Docker on the desktop, the Docker CLI on the laptop (with the Compose and Buildx plugins if you use them),
and [Tailscale](https://tailscale.com/kb/1017/install) or [another route](docs/access.md) between them. The desktop user must be
able to run `docker ps` without sudo. For rootless Docker or Podman, do step 1 and then follow [engines](docs/engines.md).

1. **Laptop: SSH.** Create a key if you have none, and give it a passphrase. Then add
   [examples/laptop/ssh_config](examples/laptop/ssh_config) to `~/.ssh/config` and replace the placeholders.

   ```bash
   ssh-keygen -t ed25519
   mkdir -p -m 700 ~/.ssh/cm
   ssh-copy-id -i ~/.ssh/id_ed25519.pub desktop
   ssh desktop docker ps
   ```

2. **Laptop: Docker context.**

   ```bash
   docker context create desktop --docker host=ssh://desktop
   docker context use desktop
   docker info --format '{{.Name}}'    # prints the desktop's name
   ```

3. **Laptop: turn off the local daemon**, if there is one. The socket matters too, because it can start the service
   again. This stops containers running on the laptop.

   ```bash
   sudo systemctl disable --now docker.service docker.socket
   ```

4. **Desktop: secure it** *(recommended)*. Follow [docs/securing-the-desktop.md](docs/securing-the-desktop.md) in order: key-only SSH, SSH only
   through the private network, and container ports on loopback. It includes the steps that keep you from locking yourself out.

To go back to a local daemon, run `docker context use default` and start the local service.

## What is here

| Path | Machine | Purpose |
| --- | --- | --- |
| [docs/securing-the-desktop.md](docs/securing-the-desktop.md) | both | Threat model, key-only sshd, restricted keys |
| [docs/engines.md](docs/engines.md) | both | Rootful Docker, rootless Docker, rootless Podman |
| [docs/access.md](docs/access.md) | both | Tailscale and its alternatives |
| [docs/firewalls.md](docs/firewalls.md) | desktop | ufw, firewalld, nftables, published ports |
| [docs/pitfalls.md](docs/pitfalls.md) | both | What behaves differently with a remote daemon |
| [examples/laptop/](examples/laptop/) | laptop | SSH config, access variants, WireGuard, zram, cleanup timer |
| [examples/desktop/](examples/desktop/) | desktop | sshd drop-in, `daemon.json`, WireGuard, nftables |
| [INSTALL.md](INSTALL.md) | both | Setup instructions for AI agents |
| [bin/inspect](bin/inspect) | both | Read-only report about a machine |
| [bin/mcp-desktop-run](bin/mcp-desktop-run) | desktop | Runs an MCP server with only its own secrets |
| [bin/cache-cleanup](bin/cache-cleanup) | laptop | Trims large developer caches; dry run by default |
| [skills/create-desktop-mcp/](skills/create-desktop-mcp/SKILL.md) | laptop | Claude Code skill that adds MCP servers this way |

## Optional parts

### MCP servers on the desktop

MCP servers that use stdio work over SSH, which saves the laptop's memory and keeps tokens off its disk. Install
[bin/mcp-desktop-run](bin/mcp-desktop-run) in a directory on the desktop's `PATH`, then on the laptop:

```bash
claude mcp add --scope user NAME -- ssh -T -o BatchMode=yes desktop 'mcp-desktop-run NAME -- COMMAND'
```

Secrets go in `~/.config/mcp-desktop/NAME.env` on the desktop, with mode 600. To use the skill, copy
`skills/create-desktop-mcp` to `~/.claude/skills/`.

### Clean up caches

```bash
bin/cache-cleanup             # only lists what it would do
bin/cache-cleanup --delete    # does it
```

It covers uv, npm, pnpm, pip, yay, thumbnails and three browsers. `--help` lists the limits and the options that remove
more. The [timer](examples/laptop/cache-cleanup.timer) runs its [service](examples/laptop/cache-cleanup.service) weekly
**with `--delete`**, so read a dry run first. It expects the script in `~/.local/bin`.

```bash
cp examples/laptop/cache-cleanup.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now cache-cleanup.timer
```

### Memory

[zram-generator.conf](examples/laptop/zram-generator.conf) adds compressed swap in RAM, as large as the RAM itself. That is
the maximum amount of data it can hold, not memory reserved in advance. [99-zram.conf](examples/laptop/99-zram.conf) sets
`vm.swappiness` to 80. The kernel documentation says
[values above 100 can be considered](https://docs.kernel.org/admin-guide/sysctl/vm.html#swappiness) for swap in memory,
so a higher value may suit you better.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| `Cannot connect to the Docker daemon at unix:///var/run/docker.sock` | The local context is active: `docker context use desktop` |
| The wrong daemon answers | `docker context show` and `echo $DOCKER_HOST`; the variable wins |
| `error during connect ... exit status 255` | SSH failed. Its real message is at the end of the line; try `ssh desktop true` |
| `Permission denied (publickey)` | `ssh -v -S none desktop`; is the key in the desktop's `~/.ssh/authorized_keys`? |
| `permission denied` on `docker.sock` | The desktop user is not in the `docker` group, or the connection predates it: `ssh -O exit desktop` |
| `docker: command not found` through SSH | Remote `PATH`: `ssh desktop 'command -v docker'` |
| Commands hang after suspend | `ssh -O exit desktop` |
| Every command is slow | `ssh -O check desktop` should print `Master running` |
| Container files are missing | [Bind mounts use the desktop's files](docs/pitfalls.md#bind-mounts-use-the-desktops-files) |
| `localhost:PORT` does not answer | [Published ports open on the desktop](docs/pitfalls.md#published-ports-open-on-the-desktop) |

## Speed

On the reference laptop, one `docker ps` over the shared connection took 0.13 s. This is a single measurement, not a
benchmark. Your network decides the result.

## License

[MIT](LICENSE)
