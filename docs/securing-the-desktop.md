# Security

Anyone who can use the laptop's SSH key controls the desktop's Docker daemon. This page says
what that means and how to narrow it. Commands marked **desktop** change a machine you may only
reach remotely, so read the lockout steps before you run them.

- [Threat model](#threat-model)
- [The docker group is root](#the-docker-group-is-root)
- [Key-only SSH without locking yourself out](#key-only-ssh-without-locking-yourself-out)
- [Optional: a key that can only reach Docker](#optional-a-key-that-can-only-reach-docker)
- [MCP secrets](#mcp-secrets)
- [What was tested](#what-was-tested)

Do these in order: key-only SSH here, then limit SSH to [one route](access.md) with your [firewall](firewalls.md), publish
container ports [on loopback](firewalls.md#published-container-ports), and consider a [rootless engine](engines.md).

## Threat model

| Threat | What helps | What remains |
| --- | --- | --- |
| Internet scans for open Docker APIs | The daemon has no TCP listener; Docker is reached only through SSH | Nothing, as long as 2375/2376 stay closed |
| Password guessing against sshd | Key-only login; SSH reachable only through a private network | sshd vulnerabilities, for devices on that network |
| Another device on the home network | A firewall rule limited to the private interface; ports published on loopback | Any other service the desktop exposes |
| Stolen laptop | Disk encryption, a passphrase on the SSH key | An unlocked session. Remove the key and the device, see below |
| Malicious code running as you on the laptop | A restricted key plus a rootless engine under a separate account | It can use your agent or an open shared connection |
| Malicious image or container | A rootless engine | It can use the network and whatever you mounted |

If the laptop is lost: delete its line from `~/.ssh/authorized_keys` on the desktop, end its open
sessions, remove the device from your private network (Tailscale or ZeroTier console, or the WireGuard peer), and replace every secret the SSH user
could read.

Do not expose the Docker API with `-H tcp://...` for convenience. Docker supports TCP with mutual TLS,
but that is a second set of root-equivalent keys to manage. SSH already does the job.

## The docker group is root

Docker's documentation says the `docker` group
[grants root-level privileges](https://docs.docker.com/engine/install/linux-postinstall/#manage-docker-as-a-non-root-user).
A member can start a container that mounts `/` and edit any file on the host. With rootful Docker,
therefore:

> laptop SSH key = root on the desktop

`PermitRootLogin no` does not change that. Protect the key accordingly: use one key per laptop, give it
a passphrase, and keep `ForwardAgent no`. To remove the root equivalence, use a [rootless engine](engines.md).

## Key-only SSH without locking yourself out

*Recommended.* The drop-in is
[examples/desktop/10-remote-dockerd.conf](../examples/desktop/10-remote-dockerd.conf).

**A trap with this setup:** the laptop reuses an open SSH connection (`ControlMaster`). While it is open,
`ssh desktop` succeeds even if every new login would fail. Test with `ssh -S none desktop`, which
ignores the shared connection.

1. **Laptop:** confirm that a new login works with the key alone.

   ```bash
   ssh -S none -o PreferredAuthentications=publickey desktop true && echo key works
   ```

   If this fails, stop and run `ssh-copy-id -i ~/.ssh/id_ed25519.pub desktop` first.

2. **Laptop:** open a session to the desktop and **leave it open until step 6**. It is your way back in.
   Physical access to the desktop is a good second one.

   ```bash
   ssh -S none desktop
   ```

3. **Desktop:** install the drop-in and check the syntax. Do not continue if `sshd -t` prints an error.

   ```bash
   sudo install -m 644 10-remote-dockerd.conf /etc/ssh/sshd_config.d/10-remote-dockerd.conf
   sudo sshd -t
   ```

4. **Desktop:** check the values that will apply. `sshd -t` accepts a valid file that is overridden by another.

   ```bash
   sudo sshd -T | grep -iE '^(passwordauthentication|kbdinteractiveauthentication|authenticationmethods|permitrootlogin)'
   ```

   sshd uses the *first* value it finds and reads drop-ins in name order. If the output still says
   `PasswordAuthentication yes`, an earlier file sets it, or `sshd_config` sets it above its `Include` line.

5. **Desktop:** reload. Existing sessions stay open.

   ```bash
   sudo systemctl reload sshd    # the unit is called ssh on Debian and Ubuntu
   ```

6. **Laptop, second terminal:** test a new login, then confirm that passwords are refused.

   ```bash
   ssh -S none desktop true && echo new login works
   ssh -S none -o PreferredAuthentications=password,keyboard-interactive -o BatchMode=yes desktop true
   # expected: Permission denied (publickey)
   ```

   If the new login fails, use the session from step 2:

   ```bash
   sudo rm /etc/ssh/sshd_config.d/10-remote-dockerd.conf && sudo sshd -t && sudo systemctl reload sshd
   ```

## Optional: a key that can only reach Docker

The Docker CLI runs one command over SSH, `docker system dial-stdio`. A separate key can be limited to it in the
desktop's `~/.ssh/authorized_keys`:

```text
restrict,command="docker system dial-stdio" ssh-ed25519 AAAA... laptop-docker
```

This key gets no shell and no port forwarding. Give it its own `Host` alias and use that alias in the Docker
context. With rootful Docker it is **not** a security boundary, because the Docker API alone is enough to become
root. It is useful together with a [rootless engine under a separate account](engines.md#a-separate-account). The laptop's own
arguments are ignored, so the socket goes in the forced command:

- Rootless Docker: `docker --host=unix:///run/user/1001/docker.sock system dial-stdio`
- Rootless Podman, used with the Docker client: `podman system dial-stdio`. The Podman client cannot use such a key,
  because it forwards the socket itself.

## MCP secrets

[bin/mcp-desktop-run](../bin/mcp-desktop-run) reads secrets from a mode-600 file on the desktop, so they are not
stored on the laptop, in its backups, or in an MCP client's configuration.

That protects against leaks from the laptop's disk. It does not protect against someone who can log in as
you: a normal shell key can read the same files. Rotate the secrets if the laptop is compromised.

The env file is executed by bash. Only you should be able to write to it.

## What was tested

Tested on Linux with OpenSSH 10.6 and Docker 29.10.2, using an unprivileged sshd on loopback:

- the sshd drop-in: syntax, effective values, file order, key login, password refusal
- an open shared connection hiding a failed login, and `-S none` revealing it
- Docker over the example SSH config, with and without a socket path in the URL (read-only commands)
- the restricted key: Docker works, and other commands and port forwarding do not

**Not tested**: the forced commands for rootless Docker and Podman. The other guides list their own tests.
