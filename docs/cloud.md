# Cloud instances and VPS

A rented machine works like any other remote: SSH in, run the engine there, point a Docker context at it. This page covers what is different.
The details are for AWS EC2; other providers have equivalents under other names.

- [Choose the machine](#choose-the-machine)
- [Log in](#log-in)
- [Network](#network)
- [Cost and stopping](#cost-and-stopping)
- [Disks](#disks)
- [Cloud credentials](#cloud-credentials)

## Choose the machine

- **Processor.** Images are built for the remote's type. AWS instances with a Graviton processor are `aarch64`; Intel and AMD ones are `x86_64`.
- **GPU.** Check the GPU's maker before you pick a size. On AWS, G4dn has NVIDIA GPUs and G4ad has AMD GPUs. G5g combines NVIDIA GPUs with an
  `aarch64` processor, so `x86_64` CUDA images do not run on it. Set up containers as in [GPU](engines.md#gpu).
- **Image.** An image with drivers already installed saves the hardest step of a GPU setup.
- **Distance.** Every build context and tunnel crosses the internet. Choose a region near you.

## Log in

Cloud images have a fixed first user, such as `ubuntu` or `ec2-user`. Set it as `User` in the
[SSH config](../examples/client/ssh_config), with `IdentityFile` pointing to the key you chose when creating the instance.

That user can usually run `sudo` without a password. Its key is therefore root on the machine even without Docker, so a
rootless engine helps only [under a separate account](engines.md#a-separate-account).

## Network

A new instance often accepts SSH from the whole internet. Pick one:

1. Best: a private route, such as [Tailscale](access.md#tailscale), [WireGuard](access.md#wireguard) or
   [Session Manager](access.md#aws-session-manager), and no inbound rule for port 22.
2. Acceptable: an inbound rule for port 22 that allows only your own address. It breaks when your address changes.

Never open 2375 or 2376, and do not open container ports. Use an [SSH tunnel](pitfalls.md#published-ports-open-on-the-remote).

**The public address changes.** An EC2 instance gets a
[new public address](https://repost.aws/knowledge-center/ec2-recover-ip-address) when it is stopped and started. Use a private route, whose
address stays the same, or an Elastic IP. After a change, run `ssh -O exit remote` and check the host key: the machine is the same,
so the key must be the same too.

Keep one way in that does not depend on sshd, such as the provider's console, before you
[change sshd](securing-the-remote.md#key-only-ssh-without-locking-yourself-out) or a [firewall](firewalls.md).

## Cost and stopping

The instance costs money while it runs, whether or not a container does. A stopped EC2 instance is
[not charged for usage](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-instance-lifecycle.html), but its EBS volumes still are. GPU
instances are expensive to forget, so set a budget alert or an automatic stop.

Disconnecting the client does not stop anything. Containers keep running on the remote.

## Disks

Some instance types include fast local disks, called *instance store* on AWS. Their data survives a reboot but is
[erased when the instance is stopped](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/instance-store-lifetime.html). Do not keep Docker volumes
you need on such a disk. Images and build cache are fine there.

Root disks are often small, and GPU images are large. Check with `docker system df` and `ssh remote df -h`.

## Cloud credentials

If the instance has an IAM role, programs on it can get the role's credentials from the metadata service. Containers can too, unless you
prevent it. Whoever controls Docker on the instance then also has the role's permissions in your AWS account.

- Do not attach a role you do not need, and give a needed one few permissions.
- Require IMDSv2 with a hop limit of 1, which keeps containers on Docker's default network from getting a token:

  ```bash
  aws ec2 modify-instance-metadata-options --instance-id YOUR-INSTANCE-ID \
      --http-tokens required --http-put-response-hop-limit 1
  ```

  Containers with `--network host` can still reach it.

## What was tested

Nothing on this page was run on a cloud machine. It comes from the linked documentation.
