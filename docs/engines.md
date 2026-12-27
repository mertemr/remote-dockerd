# Container engines

The client needs only an SSH connection to a socket on the remote. What listens on that socket is your choice.

| | Rootful Docker | Rootless Docker | Rootless Podman |
| --- | --- | --- | --- |
| Client's SSH key can become root on the remote | **yes** | no* | no* |
| Client command | `docker` | `docker` | `podman` or `docker` |
| `docker build` with BuildKit | yes | yes | no, use `podman build` |
| Compose | yes | yes | yes, with limits |
| Ports below 1024 | yes | extra setup | extra setup |
| Memory when idle | daemon runs | daemon runs | service stops when unused |
| Verified in this repository | connection tested | from documentation | from documentation and source code |

\* As long as the account has no sudo rights and is not in the `docker` group. The key still gives everything that
account can read, so [use a separate account](#a-separate-account).

**Which one?** Rootful Docker for the fewest surprises, if you accept that the client's key is root. Rootless Docker for
a safer setup with the same tools. Rootless Podman if you already use Podman or do not want a permanent daemon.

## A separate account

For both rootless engines, the strict form is an account used for nothing else, without sudo and without the
`docker` group. Call it `containers`:

1. As an administrator, create it and add the client's public key to its `~/.ssh/authorized_keys`. If the sshd drop-in
   has an `AllowUsers` line, add the account there.
2. Check that `/etc/subuid` and `/etc/subgid` have a line for it with at least 65,536 IDs.
3. Let its services run while nobody is logged in: `sudo loginctl enable-linger containers`
4. On the client, add a `Host remote-containers` block that differs from `remote` only in `User containers`.

Then log in as that account **over SSH** for the steps below. `sudo su` does not create the user session that
systemd needs.

Socket paths contain the numeric user ID. Get it with `ssh remote-containers id -u`; the examples use `1001`.

## Rootless Docker

The daemon and the containers run
[without root privileges](https://docs.docker.com/engine/security/rootless/). On the remote, as `containers`:

```bash
dockerd-rootless-setuptool.sh install    # add --force if the system-wide daemon keeps running
systemctl --user enable --now docker
```

Docker's own packages put the script in `docker-ce-rootless-extras`. Other distributions may package it separately or
not at all.

On the client:

```bash
docker context create remote-rootless --docker host=ssh://remote-containers/run/user/1001/docker.sock
docker --context remote-rootless info --format '{{.SecurityOptions}}'    # should mention rootless
```

With the socket path in the context, the remote shell does not need `DOCKER_HOST`.

Read the [known limitations](https://docs.docker.com/engine/security/rootless/troubleshoot/#known-limitations) first.
Rootless Docker keeps its own images and volumes; nothing moves over from the rootful daemon. Its settings are in
`~/.config/docker/daemon.json`, not `/etc/docker`.

## Rootless Podman

Podman has no permanent daemon. systemd starts its API service when something connects to the socket and lets it stop
again when idle. On the remote, as `containers`:

```bash
systemctl --user enable --now podman.socket
podman --remote info
```

### With the Podman client

This has the fewest compatibility problems. Install Podman, or only `podman-remote`, on the client:

```bash
podman system connection add --default --identity ~/.ssh/id_ed25519 \
    remote ssh://containers@YOUR-REMOTE-ADDRESS/run/user/1001/podman/podman.sock
podman --remote ps
```

By default Podman uses its own SSH client, not the `ssh` command. Give it the real address, not an alias
from `~/.ssh/config`, and do not expect it to share the `ControlMaster` connection.

### With the Docker client

Podman also offers a Docker-compatible API. The simplest route is to forward the socket, which is also what
[Podman's documentation recommends](https://docs.podman.io/en/latest/markdown/podman-system-service.1.html) for remote
access:

```bash
ssh -S none -N -o ExitOnForwardFailure=yes -o StreamLocalBindUnlink=yes \
    -L "$XDG_RUNTIME_DIR/podman-remote.sock:/run/user/1001/podman/podman.sock" remote-containers
```

Leave it running, and in another terminal:

```bash
docker context create remote-podman --docker "host=unix://$XDG_RUNTIME_DIR/podman-remote.sock"
docker --context remote-podman ps
```

`StreamLocalBindUnlink` replaces a socket file left behind by a connection that was killed. Without it, the next start
fails with `Address already in use`.

An `ssh://` context can work too, but Docker then runs a command named `docker` on the remote. It needs the
`podman-docker` package there, or the Docker CLI.

Know the limits before you choose this:

- **API version.** Podman 5.8 and later offer Docker API 1.44; 5.4 and earlier stop at 1.41. Some recent Docker clients
  require at least 1.44.
- **Builds.** Podman's API has no BuildKit. Use `podman build`. For Compose files with `build:`, Podman's release notes
  suggest `DOCKER_BUILDKIT=0`.
- **Compose.** `podman compose` calls an external tool, `docker-compose` or `podman-compose`. One of them must be installed.
- **Short image names.** Write `docker.io/library/nginx` instead of `nginx`. How Podman resolves short names depends on
  the remote's `registries.conf`.

## Rootless ports

Both rootless engines need extra configuration for ports below 1024. The easiest answer is a high port and an
[SSH tunnel](pitfalls.md#published-ports-open-on-the-remote).

Published ports still open on every address by default. To make loopback the default in Podman, add this to
`~/.config/containers/containers.conf`:

```toml
[network]
default_host_ips = ["127.0.0.1", "::1"]
```

## GPU

Containers on the remote can use its GPU while the client needs none. For NVIDIA:

1. Install the driver on the remote and check it with `nvidia-smi`.
2. Install the
   [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html).
3. Configure Docker. This edits `/etc/docker/daemon.json`, so back it up. The restart can interrupt running containers.

   ```bash
   sudo nvidia-ctk runtime configure --runtime=docker
   sudo systemctl restart docker
   ```

   Rootless Docker needs different commands; see the toolkit's guide.

4. From the client:

   ```bash
   docker run --rm --gpus all ubuntu nvidia-smi
   ```

In Compose, reserve the GPU with
[`deploy.resources.reservations.devices`](https://docs.docker.com/compose/how-tos/gpu-support/). AMD GPUs do not use this toolkit.

## Switching

Contexts exist side by side, so you can try an engine without giving up the old one:

```bash
docker context ls
docker context use remote
```

`cache-cleanup --docker-build-cache` and all other commands act on the active context.

## What was tested

Forwarding a socket over SSH and using it with the Docker client was tested with rootful Docker's socket. Podman's API version, missing
BuildKit support and `system dial-stdio` command were checked in its source code (6.2.1). No rootless Docker daemon or
Podman service and no GPU container was run, so treat those steps as documentation until you have tried them.
