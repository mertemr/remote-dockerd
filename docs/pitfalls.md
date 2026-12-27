# Pitfalls

One rule explains most of them: **the CLI runs on the laptop, and everything else happens on the desktop.**

## Bind mounts use the desktop's files

`docker run -v ./src:/app` does not mount the laptop's `src`. The laptop turns it into an absolute path, and the
daemon looks for that path on the desktop. With `-v`, a missing path is
[created as an empty directory](https://docs.docker.com/engine/storage/bind-mounts/), so the container starts and
sees no files. `--mount type=bind` reports an error instead, which makes it the better choice here.

What to do:

- Copy code into the image with `COPY`. The build context is uploaded from the laptop.
- For live editing, use [Compose Watch](https://docs.docker.com/compose/how-tos/file-watch/), which copies changed
  files into the container: `docker compose watch`.
- Use named volumes for data. They live on the desktop.
- Copy single files with `docker cp`.
- If a project depends on bind mounts, keep it on the desktop and work there over SSH.

In Compose, `env_file` is read on the laptop, while the source of a bind mount is looked up on the desktop.
`docker compose config` shows the resolved result.

## Published ports open on the desktop

After `docker run -p 127.0.0.1:8080:80 nginx`, `localhost:8080` on the **laptop** is empty. Open a tunnel:

```bash
ssh -O forward -L 8080:127.0.0.1:8080 desktop   # add it to the shared connection
ssh -O cancel  -L 8080:127.0.0.1:8080 desktop   # remove it
```

`-O` needs an open shared connection; any `ssh desktop true` creates one.

`ssh -N -L 8080:127.0.0.1:8080 desktop` also works, but over a shared connection the tunnel stays open after
you stop that command. Use `-O cancel`, or add `-S none` to give the tunnel its own connection.

Without `127.0.0.1`, the port opens on all of the desktop's addresses and
[ufw does not block it](securing-the-desktop.md#published-container-ports-skip-ufw).

## The build context is uploaded

A build sends the files it needs from the laptop to the desktop. Over a slow link, a forgotten
`node_modules` or `.git` hurts. Add a [`.dockerignore`](https://docs.docker.com/build/concepts/context/#dockerignore-files)
and check the `transferring context` line in the build output. `.dockerignore` also keeps `.env` files out of images.

## Commands affect the desktop

`docker system prune`, `docker volume rm` and `docker compose down -v` delete things on the desktop, including those
of other projects. Check the target first:

```bash
docker context show
docker --context default ps     # one command against the local daemon
```

`DOCKER_HOST` overrides the selected context. If the wrong daemon answers, run `echo $DOCKER_HOST`.

For the same reason, `cache-cleanup` touches Docker only with `--docker-build-cache`.

## The local daemon can come back

Disabling `docker.service` is not enough. If `docker.socket` is enabled, systemd starts the daemon as soon as
something opens the local socket. Disable both on the laptop:

```bash
sudo systemctl disable --now docker.service docker.socket
```

## The shared SSH connection

- **`cannot bind to path ... No such file or directory`:** the socket directory is missing. Run `mkdir -p -m 700 ~/.ssh/cm`.
- **`path ... too long for Unix domain socket`:** use a shorter `ControlPath`. `%C` is a fixed-length hash.
- **Commands hang after suspend or a network change:** the old connection is dead. Run `ssh -O exit desktop`. The example's
  `ServerAliveInterval 15` with `ServerAliveCountMax 3` ends it after about 45 seconds.
- **Changed SSH settings or group membership have no effect:** you are still on the old connection. Run
  `ssh -O exit desktop` and reconnect.
- **`Session open refused by peer`:** more simultaneous commands than sshd's `MaxSessions` (default 10). ssh opens a separate
  connection and continues, so this is only a warning.

## The remote shell is not your terminal

`ssh desktop COMMAND` runs a non-interactive shell with the desktop user's login shell, which may be fish or zsh.

- Its `PATH` can differ. Check with `ssh desktop 'command -v docker mcp-desktop-run'`.
- Put the whole remote command in single quotes.
- Shell startup files must not print anything. Extra output breaks Docker and MCP, which both use stdout.

## Registry logins are on the laptop

`docker login` saves credentials on the client. Without a credential store they are only base64-encoded in
`~/.docker/config.json`, so [configure one](https://docs.docker.com/reference/cli/docker/login/#credential-stores).

## No desktop, no Docker

If the desktop is asleep, off or offline, nothing works, including builds. Turn off automatic suspend on it, or keep a small
local fallback and accept its memory use.
