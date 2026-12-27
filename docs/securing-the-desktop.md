# Security

Anyone who can use the laptop's SSH key controls the desktop's Docker daemon. This page says
what that means and how to narrow it. Commands marked **desktop** change a machine you may only
reach remotely, so read the lockout steps before you run them.

- [Threat model](#threat-model)
- [The docker group is root](#the-docker-group-is-root)
- [Key-only SSH without locking yourself out](#key-only-ssh-without-locking-yourself-out)
- [Limit SSH to Tailscale](#limit-ssh-to-tailscale)
- [Published container ports skip ufw](#published-container-ports-skip-ufw)
- [Safer: rootless Docker under its own account](#safer-rootless-docker-under-its-own-account)
- [Optional: a key that can only reach Docker](#optional-a-key-that-can-only-reach-docker)
- [MCP secrets](#mcp-secrets)
- [What was tested](#what-was-tested)

## Threat model

| Threat | What helps | What remains |
| --- | --- | --- |
| Internet scans for open Docker APIs | The daemon has no TCP listener; Docker is reached only through SSH | Nothing, as long as 2375/2376 stay closed |
| Password guessing against sshd | Key-only login; SSH reachable only through Tailscale | sshd vulnerabilities, for hosts on your tailnet |
| Another device on the home network | ufw rule limited to `tailscale0`; ports published on loopback | Any other service the desktop exposes |
| Stolen laptop | Disk encryption, a passphrase on the SSH key | An unlocked session. Remove the key and the device, see below |
| Malicious code running as you on the laptop | A restricted key plus rootless Docker under a separate account | It can use your agent or an open shared connection |
| Malicious image or container | Rootless Docker | It can use the network and whatever you mounted |

If the laptop is lost: delete its line from `~/.ssh/authorized_keys` on the desktop, end its open
sessions, remove the device in the Tailscale admin console, and replace every secret the SSH user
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
a passphrase, and keep `ForwardAgent no`.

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

## Limit SSH to Tailscale

*Recommended.* sshd normally listens on every interface. Instead of binding it to the Tailscale address,
which can fail when sshd starts before that address exists, leave it alone and filter with ufw.

Before you start:

- Connect **through the Tailscale name or address**, and keep that session open.
- [Disable key expiry](https://tailscale.com/kb/1028/key-expiry) for the desktop, or note when it expires.
  Once SSH works only over Tailscale, an expired key means no remote access.

```bash
# desktop
sudo ufw status verbose        # the default for incoming should be deny
sudo ufw allow in on tailscale0 to any port 22 proto tcp
```

From the laptop, check that `ssh -S none desktop true` works. Only then remove the broad rule:

```bash
# desktop
sudo ufw status numbered
sudo ufw delete allow 22/tcp   # or: sudo ufw delete <number>, if the rule is written differently
```

Test again from the laptop with `ssh -S none desktop true`. Then try the desktop's LAN address, which should
now time out. To undo this, run `sudo ufw allow 22/tcp`. A LAN alias in `~/.ssh/config` stops working by design.

**ufw does not restrict tailnet devices.** By default `tailscaled` adds its own rule that
[accepts everything arriving on its interface](https://github.com/tailscale/tailscale/blob/main/util/linuxfw/iptables_runner.go).
A new tailnet also [allows all devices to reach each other](https://tailscale.com/kb/1018/acls). To let only
the laptop reach the desktop, and only on port 22, use
[grants](https://tailscale.com/kb/1324/grants) in the tailnet policy file:

```json
{
  "grants": [
    { "src": ["YOUR-LAPTOP-TAILSCALE-IP"], "dst": ["YOUR-DESKTOP-TAILSCALE-IP"], "ip": ["tcp:22"] }
  ]
}
```

This denies everything not listed. Add grants for your other devices before you save it.

## Published container ports skip ufw

`docker run -p 8080:80` listens on all of the desktop's addresses, and Docker's documentation says such traffic
[is diverted before ufw's rules apply](https://docs.docker.com/engine/network/packet-filtering-firewalls/#docker-and-ufw).
A ufw "deny" does not close the port.

- Publish on loopback, `-p 127.0.0.1:8080:80`, and use an
  [SSH tunnel](pitfalls.md#published-ports-open-on-the-desktop).
- *Recommended:* make loopback the default with
  [examples/desktop/daemon.json](../examples/desktop/daemon.json). Merge it into an existing
  `/etc/docker/daemon.json` instead of overwriting that file, run
  `sudo dockerd --validate --config-file /etc/docker/daemon.json`, then restart Docker, which can
  interrupt running containers. `default-network-opts` applies to networks created afterwards. An explicit
  address such as `-p 0.0.0.0:8080:80` still overrides the default, and Swarm services ignore it.

## Safer: rootless Docker under its own account

*Recommended if you can accept its limits.* In
[rootless mode](https://docs.docker.com/engine/security/rootless/) the daemon and containers run without root,
so the laptop's key no longer gives root on the desktop. Under your everyday account, however, it still gives
access to everything in your home directory. The stricter form is a separate account with no sudo rights and
no `docker` group membership:

1. Create the account and add the laptop's public key to its `~/.ssh/authorized_keys`. If the sshd drop-in
   has an `AllowUsers` line, add the account there too.
2. Log in as that account **over SSH**, not with `sudo su`, and run `dockerd-rootless-setuptool.sh install`.
   On Arch-based systems check how your distribution packages rootless Docker. If the system daemon keeps
   running, the tool asks for `--force`.
3. Run `systemctl --user enable docker` as that account and `sudo loginctl enable-linger ACCOUNT` as an
   administrator, so it starts at boot.
4. Put the socket path in the laptop's context, so the remote shell does not need `DOCKER_HOST`. Replace
   `1001` with the account's `id -u`:

   ```bash
   docker context create desktop-rootless --docker host=ssh://ACCOUNT@desktop/run/user/1001/docker.sock
   ```

Read the [known limitations](https://docs.docker.com/engine/security/rootless/troubleshoot/#known-limitations)
first. For example, ports below 1024 and some resource limits need extra setup. Images and volumes do
not move over from the rootful daemon.

## Optional: a key that can only reach Docker

The Docker CLI runs one command over SSH, `docker system dial-stdio`. A separate key can be limited to it in the
desktop's `~/.ssh/authorized_keys`:

```text
restrict,command="docker system dial-stdio" ssh-ed25519 AAAA... laptop-docker
```

This key gets no shell and no port forwarding. Give it its own `Host` alias and use that alias in the Docker
context. With rootful Docker it is **not** a security boundary, because the Docker API alone is enough to become
root. It is useful together with a rootless daemon under a separate account. For a socket path as in step 4
above, put `docker --host=unix:///run/user/1001/docker.sock system dial-stdio` in the forced command, since the
laptop's own arguments are ignored.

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
- `daemon.json`, with `dockerd --validate` only

**Not tested**, and based on the linked documentation: the ufw steps, the Tailscale grants, a running rootless
daemon, and the effect of `daemon.json` on a live daemon.
