# Reaching the desktop

Everything here gives the laptop one thing: a route to the desktop's SSH port. Docker, Podman and the MCP servers do not
care which route it is. Only `HostName` in `~/.ssh/config` changes.

| Method | Needs | Works behind CGNAT | Who can see or stop it | Choose it when |
| --- | --- | --- | --- | --- |
| [Tailscale](#tailscale) | account | yes | Tailscale runs the control server | you want the least work |
| [Headscale](#headscale) | your own public server | yes | only you | you want Tailscale without the company |
| [WireGuard](#wireguard) | a forwarded UDP port | no | only you | your router has a public address |
| [ZeroTier](#zerotier) | account | yes | ZeroTier runs the controller | you already use it |
| [Cloudflare Tunnel](#cloudflare-tunnel) | account and a domain | yes | Cloudflare carries the traffic | UDP is blocked where you work |
| [Jump host](#jump-host) | your own public server | with a VPN or reverse tunnel | only you | you already have a server |
| [LAN only](#lan-only) | nothing | not applicable | only you | the laptop never leaves home |

CGNAT means that your provider shares one public address between customers, so port forwarding cannot work. You probably have it
if the WAN address in your router differs from the one a "what is my IP" site shows.

SSH encrypts and authenticates the session in every case. A relay in the middle cannot read it, as long as you check the
desktop's host key on the first connection.

**Do not forward port 22 from the router to the desktop.** It works, but the whole internet can then try to log in to an
account that may be root through Docker. If you have no other choice, key-only login is mandatory.

After choosing, limit SSH to that route: see [firewalls](firewalls.md).

## Tailscale

The setup this repository started from. [Install it](https://tailscale.com/kb/1017/install) on both machines and use the
desktop's MagicDNS name as `HostName`. The interface is `tailscale0`.

- A device's key [expires](https://tailscale.com/kb/1028/key-expiry), after 180 days by default. Disable expiry for the
  desktop, or you can lose remote access while you are away.
- A new tailnet [lets all devices reach each other](https://tailscale.com/kb/1018/acls). To allow only the laptop, and only
  to SSH, use [grants](https://tailscale.com/kb/1324/grants) in the policy file:

  ```json
  {
    "grants": [
      { "src": ["YOUR-LAPTOP-TAILSCALE-IP"], "dst": ["YOUR-DESKTOP-TAILSCALE-IP"], "ip": ["tcp:22"] }
    ]
  }
  ```

  This denies everything not listed. Add grants for your other devices before you save it.

## Headscale

[Headscale](https://headscale.net/) is an open source replacement for Tailscale's control server. The normal Tailscale
clients connect to your server instead:

```bash
sudo tailscale up --login-server https://YOUR-HEADSCALE-SERVER
```

The interface, MagicDNS and grants work as above. You now maintain a public server. If it is compromised, an attacker can add
devices to your network, so keep the desktop's firewall and key-only SSH.

## WireGuard

A direct tunnel with no third party. The desktop's router must forward one UDP port to it. WireGuard does not answer
packets from unknown keys, so the open port is hard to notice.

1. On each machine, create a key pair. Private keys never leave the machine:

   ```bash
   sudo sh -c 'umask 077; wg genkey > /etc/wireguard/desktop.key; wg pubkey < /etc/wireguard/desktop.key'
   ```

   It prints the public key. Use `laptop.key` on the laptop.

2. Install [examples/desktop/wg0.conf](../examples/desktop/wg0.conf) and
   [examples/laptop/wg0.conf](../examples/laptop/wg0.conf) as `/etc/wireguard/wg0.conf` and put in the public keys. Change
   `10.8.0.x` if your networks already use it.

3. Forward UDP 51820 on the router, open it in the desktop's firewall, and start the tunnel on both machines:

   ```bash
   sudo systemctl enable --now wg-quick@wg0
   ```

4. Set `HostName 10.8.0.1` in `~/.ssh/config`.

If the home address changes, use dynamic DNS for `Endpoint`. `wg-quick` resolves the name only when it starts, so restart
the tunnel after a change.

## ZeroTier

A virtual network similar to a LAN. [Create a network](https://docs.zerotier.com/start/), keep it private, then on both
machines:

```bash
sudo zerotier-cli join YOUR-NETWORK-ID
sudo zerotier-cli listnetworks
```

Authorize both devices in ZeroTier Central. `listnetworks` shows the address to use as `HostName` and the interface, whose name
starts with `zt`.

## Cloudflare Tunnel

`cloudflared` on the desktop connects outwards to Cloudflare, so no port is open at home. You need a domain on Cloudflare. Follow
[Cloudflare's guide](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/use-cases/ssh/ssh-cloudflared-authentication/)
to publish `localhost:22`, then use the `desktop-via-cloudflare` block in
[examples/laptop/ssh_config.access](../examples/laptop/ssh_config.access).

- **Protect the hostname with an Access policy.** Without one, anyone who knows the name reaches your SSH login.
- Access opens a browser to sign in. When that sign-in expires, Docker commands and MCP servers fail until you repeat it. Run
  `ssh desktop-via-cloudflare true` in a terminal first.
- sshd sees connections from loopback. Firewall rules for SSH do not filter this route; the Access policy does.

## Jump host

If you already have a public server that can reach the desktop, for example through WireGuard:

```text
Host desktop
    HostName DESKTOP-ADDRESS-SEEN-FROM-THE-SERVER
    ProxyJump YOUR-USER@YOUR-JUMP-HOST
```

The laptop's SSH session runs end to end through the server, which cannot use your key. Do not replace this with
`ForwardAgent yes`: that would let the server's administrator log in as you.

## LAN only

Set `HostName` to the desktop's LAN address and reserve that address in the router. Limit SSH to the home subnet in the firewall.

To use the LAN at home and another route elsewhere, copy the first block of
[examples/laptop/ssh_config.access](../examples/laptop/ssh_config.access). It tests the LAN address for up to one second and falls back.
Your firewall must then allow SSH from both. After changing networks, run `ssh -O exit desktop`, because an open shared
connection keeps its old route.

## What was tested

Docker commands over the LAN fallback, a jump host and a `ProxyCommand` were run against local test SSH servers. The
Headscale, WireGuard, ZeroTier and Cloudflare steps come from their documentation and were **not** run.
