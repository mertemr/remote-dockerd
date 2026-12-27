# Firewalls

Goal: new SSH connections reach the remote only through the [route you chose](access.md). Use **one** firewall manager. If the
remote already has one, keep it.

- [Before you start](#before-you-start)
- [ufw](#ufw), [firewalld](#firewalld) or [plain nftables](#plain-nftables)
- [Published container ports](#published-container-ports)

The examples use `tailscale0`. Replace it if needed:

| Route | Interface |
| --- | --- |
| Tailscale, Headscale | `tailscale0` |
| WireGuard | `wg0` |
| ZeroTier | starts with `zt`, see `ip link` |
| LAN only | filter by subnet instead |
| Cloudflare Tunnel, AWS Session Manager | loopback; close SSH on all other interfaces |

## Before you start

A wrong rule can lock you out. With every firewall below:

1. Connect **through the new route**, not the old one, and keep that session open.
2. Add the new rule first. Remove the old one last.
3. Test each step from the client with `ssh -S none remote true`. Without `-S none`, ssh may reuse an open
   connection and prove nothing.
4. At the end, check from the LAN that the remote's LAN address no longer answers on port 22.

WireGuard also needs its own port open on the outside interface: UDP 51820.

**On a cloud machine there are two firewalls:** the provider's (a *security group* on AWS) and the one inside the machine. Both must allow a
connection. The provider's also covers published container ports, which makes it the more useful one here. Remove its rule
for port 22 last, after the new route works. See [cloud](cloud.md#network).

## ufw

```bash
sudo ufw status verbose        # the default for incoming should be deny
sudo ufw allow in on tailscale0 to any port 22 proto tcp
# test from the client, then:
sudo ufw status numbered
sudo ufw delete allow 22/tcp   # or: sudo ufw delete <number>, if the rule is written differently
```

For LAN only: `sudo ufw allow from 192.168.1.0/24 to any port 22 proto tcp`, with your subnet.
For WireGuard: `sudo ufw allow 51820/udp`.
To undo: `sudo ufw allow 22/tcp`.

ufw does not restrict tailnet devices. By default `tailscaled` adds its own rule that
[accepts everything arriving on its interface](https://github.com/tailscale/tailscale/blob/main/util/linuxfw/iptables_runner.go).
Use [grants](access.md#tailscale) for that.

## firewalld

firewalld assigns each interface to a zone. The plan is a zone that allows only SSH for the private interface, and no SSH in the
others.

```bash
sudo firewall-cmd --get-active-zones
sudo firewall-cmd --permanent --new-zone=remote-dockerd
sudo firewall-cmd --permanent --zone=remote-dockerd --add-service=ssh
sudo firewall-cmd --permanent --zone=remote-dockerd --add-interface=tailscale0
sudo firewall-cmd --reload
```

Test from the client. Then remove SSH from the zone of the LAN interface, often `public`, **without** `--permanent`:

```bash
sudo firewall-cmd --zone=public --remove-service=ssh
```

This change is temporary, which makes it a safety net: `sudo firewall-cmd --reload` or a reboot restores SSH. If a new login still
works, make it permanent:

```bash
sudo firewall-cmd --permanent --zone=public --remove-service=ssh
sudo firewall-cmd --reload
sudo firewall-cmd --list-all-zones | grep -E '^[a-z]|services:'
```

Do not put the interface in the `trusted` zone. It accepts all connections, not only SSH.

For LAN only, use `--add-source=192.168.1.0/24` instead of `--add-interface`, with your subnet.
For WireGuard: `sudo firewall-cmd --permanent --zone=public --add-port=51820/udp`, then reload.

## Plain nftables

[examples/remote/nftables-ssh.nft](../examples/remote/nftables-ssh.nft) adds one small table that drops new SSH connections from
all interfaces except loopback and the private one. It leaves other rules alone.

```bash
sudo nft --check --file nftables-ssh.nft
sudo nft --file nftables-ssh.nft
# test from the client; to undo:
sudo nft delete table inet remote_dockerd
```

The rules disappear at reboot, which is a safety net until you have tested them. To keep them, include the file from the configuration
your distribution's `nftables.service` loads, usually `/etc/nftables.conf`. If that file contains `flush ruleset`, reloading it also
deletes Docker's rules, and Docker has to be restarted afterwards.

## Published container ports

A firewall rule for SSH says nothing about containers. How `-p 8080:80` meets the firewall depends on the engine:

| Setup | Does the firewall block `-p 8080:80`? |
| --- | --- |
| Rootful Docker + ufw | **No.** The traffic is [diverted before ufw's rules](https://docs.docker.com/engine/network/packet-filtering-firewalls/#docker-and-ufw) |
| Rootful Docker or Podman + firewalld | **No**, by default. [`StrictForwardPorts=yes`](https://firewalld.org/2024/11/strict-forward-ports) in `/etc/firewalld/firewalld.conf` blocks it |
| Rootful Docker + the nftables example | **No.** The example filters only SSH |
| Rootless Docker or Podman | It should: an ordinary process on the remote holds the port. Check yours from another machine |

With `StrictForwardPorts=yes` you must open every published port in firewalld yourself.

The approach that works with all of them is not to publish on outside addresses at all:

- Use `-p 127.0.0.1:8080:80` and an [SSH tunnel](pitfalls.md#published-ports-open-on-the-remote).
- *Recommended:* make loopback the default. For rootful Docker, merge
  [examples/remote/daemon.json](../examples/remote/daemon.json) into `/etc/docker/daemon.json`, run
  `sudo dockerd --validate --config-file /etc/docker/daemon.json`, then restart Docker, which can interrupt running containers.
  `default-network-opts` applies to networks created afterwards. For Podman, see [rootless ports](engines.md#rootless-ports).

An explicit address such as `-p 0.0.0.0:8080:80` still overrides the default, and Docker Swarm services ignore it.

## What was tested

The nftables example was loaded in an isolated network namespace: SSH was accepted from the allowed interface and dropped from another,
and a second load replaced the first. `daemon.json` was checked with `dockerd --validate` only. The ufw and firewalld
steps come from their documentation and were **not** run.
