# Reaching the remote

Everything here gives the client one thing: a route to the remote's SSH port. Docker, Podman and the MCP servers do not
care which route it is. Usually only `HostName` in `~/.ssh/config` changes.

**Any method that reaches the remote's SSH port is enough**, including a VPN or mesh network that is not listed here. The table
shows common choices, not requirements. See [another method](#another-method).

| Method | Needs | Works behind CGNAT | Who can see or stop it | Choose it when |
| --- | --- | --- | --- | --- |
| [Tailscale](#tailscale) | account | yes | Tailscale runs the control server | you want the least work |
| [Headscale](#headscale) | your own public server | yes | only you | you want Tailscale without the company |
| [WireGuard](#wireguard) | one reachable UDP port | no | only you | the remote or its router has a public address |
| [ZeroTier](#zerotier) | account | yes | ZeroTier runs the controller | you already use it |
| [Cloudflare Tunnel](#cloudflare-tunnel) | account and a domain | yes | Cloudflare carries the traffic | UDP is blocked where you work |
| [Jump host](#jump-host) | your own public server | with a VPN or reverse tunnel | only you | you already have a server |
| [AWS Session Manager](#aws-session-manager) | AWS account, IAM permissions | yes | AWS carries the traffic | the remote is an EC2 instance |
| [LAN only](#lan-only) | nothing | not applicable | only you | the client never leaves that network |

CGNAT means that your provider shares one public address between customers, so port forwarding cannot work. You probably have it
if the WAN address in your router differs from the one a "what is my IP" site shows.

SSH encrypts and authenticates the session in every case. A relay in the middle cannot read it, as long as you check the
remote's host key on the first connection.

**Do not leave port 22 open to the internet.** At home that means no port forwarding to the remote. On a VPS or cloud instance it is often the
default, so close it after one of the routes below works. Otherwise anyone can try to log in to an account that may be root
through Docker. If you must keep it open, allow only your own address and use key-only login.

After choosing, limit SSH to that route: see [firewalls](firewalls.md).

## Tailscale

The setup this repository started from. [Install it](https://tailscale.com/kb/1017/install) on both machines and use the
remote's MagicDNS name as `HostName`. The interface is `tailscale0`.

- A device's key [expires](https://tailscale.com/kb/1028/key-expiry), after 180 days by default. Disable expiry for the
  remote, or you can lose access while you are away.
- A new tailnet [lets all devices reach each other](https://tailscale.com/kb/1018/acls). To allow only the client, and only
  to SSH, use [grants](https://tailscale.com/kb/1324/grants) in the policy file:

  ```json
  {
    "grants": [
      { "src": ["YOUR-CLIENT-TAILSCALE-IP"], "dst": ["YOUR-REMOTE-TAILSCALE-IP"], "ip": ["tcp:22"] }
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
devices to your network, so keep the remote's firewall and key-only SSH.

## WireGuard

A direct tunnel with no third party. One UDP port of the remote must be reachable: forward it on the
home router, or open it in the cloud provider's firewall. WireGuard does not answer
packets from unknown keys, so the open port is hard to notice.

1. On each machine, create a key pair. Private keys never leave the machine:

   ```bash
   sudo sh -c 'umask 077; wg genkey > /etc/wireguard/remote.key; wg pubkey < /etc/wireguard/remote.key'
   ```

   It prints the public key. Use `client.key` on the client.

2. Install [examples/remote/wg0.conf](../examples/remote/wg0.conf) and
   [examples/client/wg0.conf](../examples/client/wg0.conf) as `/etc/wireguard/wg0.conf` and put in the public keys. Change
   `10.8.0.x` if your networks already use it.

3. Make UDP 51820 reachable (router or cloud firewall), open it in the remote's firewall, and start the tunnel on both machines:

   ```bash
   sudo systemctl enable --now wg-quick@wg0
   ```

4. Set `HostName 10.8.0.1` in `~/.ssh/config`.

If the public address changes, use dynamic DNS for `Endpoint`. `wg-quick` resolves the name only when it starts, so restart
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

`cloudflared` on the remote connects outwards to Cloudflare, so no port has to be open. You need a domain on Cloudflare. Follow
[Cloudflare's guide](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/use-cases/ssh/ssh-cloudflared-authentication/)
to publish `localhost:22`, then use the `remote-via-cloudflare` block in
[examples/client/ssh_config.access](../examples/client/ssh_config.access).

- **Protect the hostname with an Access policy.** Without one, anyone who knows the name reaches your SSH login.
- Access opens a browser to sign in. When that sign-in expires, Docker commands and MCP servers fail until you repeat it. Run
  `ssh remote-via-cloudflare true` in a terminal first.
- sshd sees connections from loopback. Firewall rules for SSH do not filter this route; the Access policy does.

## AWS Session Manager

For an EC2 instance, SSH can run through AWS Systems Manager. The security group then needs
[no inbound port](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager.html), and the instance needs no public address
if it can reach Systems Manager another way.

1. Meet the [prerequisites](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-prerequisites.html): the SSM agent and an
   instance role on the remote; the AWS CLI and its Session Manager plugin on the client.
2. Use the `remote-via-ssm` block in [examples/client/ssh_config.access](../examples/client/ssh_config.access) with the instance ID. It
   does not change when the public address does.

You still need an SSH key on the instance. When the AWS login expires on the client, Docker commands fail until you renew it.
sshd sees these connections from loopback, so IAM controls this route, not the firewall on the instance.

## Jump host

If you already have a public server that can reach the remote, for example through WireGuard:

```text
Host remote
    HostName REMOTE-ADDRESS-SEEN-FROM-THE-SERVER
    ProxyJump YOUR-USER@YOUR-JUMP-HOST
```

The client's SSH session runs end to end through the server, which cannot use your key. Do not replace this with
`ForwardAgent yes`: that would let the server's administrator log in as you.

## LAN only

Set `HostName` to the remote's LAN address and reserve that address in the router. Limit SSH to that subnet in the firewall.

To use the LAN when you are there and another route elsewhere, copy the first block of
[examples/client/ssh_config.access](../examples/client/ssh_config.access). It tests the LAN address for up to one second and falls back.
Your firewall must then allow SSH from both. After changing networks, run `ssh -O exit remote`, because an open shared
connection keeps its old route.

## Another method

1. Connect both machines with the tool you use.
2. Set `HostName` to the address or name it gives the remote. If it uses a proxy command instead, set `ProxyCommand`.
3. Check it from the client:

   ```bash
   ssh remote true && echo ok
   ```

4. Limit SSH to that tool's interface or subnet: see [firewalls](firewalls.md).

If step 3 prints `ok`, the rest of this repository works the same way. Also check who runs the service, whether logins or
device keys expire, and which other devices can reach the remote.

## What was tested

Docker commands over the LAN fallback, a jump host and a `ProxyCommand` were run against local test SSH servers. The
Headscale, WireGuard, ZeroTier, Cloudflare and AWS steps come from their documentation and were **not** run.
