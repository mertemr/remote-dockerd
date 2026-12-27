# remote-dockerd

![docker ps çalıştıran bir laptop, tek bir SSH bağlantısıyla container dolu bir masaüstüne bağlı](assets/banner.png)

[English](README.md)

Zayıf bir laptopta Docker çalıştırmadan Docker kullanın. Laptopta yalnızca `docker` komutu bulunur. Daemon, derlemeler ve
container'lar size ait bir masaüstünde çalışır. İki makine Tailscale üzerinden SSH ile konuşur.

Bu depo her gün kullanılan bir kurulumu belgeler: 7 GB RAM'li bir laptop ve Linux yüklü bir masaüstü. İçinde yapılandırma
dosyaları, iki küçük betik ve kaçınılması gereken hatalar var. *Önerilir* diye işaretlenen kısımlar bu kurulumun ötesine
geçer; bu kurulumda denenmiş sayılmaz. Ayrıntılı belgeler İngilizcedir.

```text
 LAPTOP (daemon yok)                               MASAÜSTÜ
┌──────────────────────────┐                     ┌─────────────────────────────────┐
│ docker / compose / buildx│                     │ sshd                            │
│   context "desktop"      │                     │  ├─ docker system dial-stdio    │
│                          │   tek, paylaşılan   │  │    └─ dockerd (unix soketi)  │
│ MCP istemcisi            ├─────────────────────┤  │         └─ build, container  │
│   ssh -T desktop ...     │   SSH bağlantısı    │  └─ mcp-desktop-run <ad>        │
│                          │   (Tailscale)       │       └─ MCP sunucusu + sırlar  │
│ zram, cache-cleanup      │                     │                                 │
└──────────────────────────┘                     │ Docker TCP portu yok (2375/2376)│
                                                 └─────────────────────────────────┘
```

**Bedeli:** Masaüstü açık ve erişilebilir olmalı. Bind mount'lar ve yayımlanan portlar da masaüstüne aittir. Bir projeyi
taşımadan önce [sık düşülen hataları](docs/pitfalls.md) okuyun.

**Tek cümlede güvenlik:** Normal bir Docker kurulumunda laptoptaki SSH anahtarı, masaüstünde root yetkisine eşdeğerdir.
Bkz. [güvenlik](docs/securing-the-desktop.md).

## Hızlı başlangıç

Dosyaları iki makineye de alın:

```bash
git clone https://github.com/mertemr/remote-dockerd.git
```

Masaüstünde Docker, laptopta Docker CLI (kullanıyorsanız Compose ve Buildx eklentileriyle), ikisinde de
[Tailscale](https://tailscale.com/kb/1017/install) gerekir. Masaüstündeki kullanıcı `docker ps` komutunu sudo olmadan
çalıştırabilmelidir.

1. **Laptop: SSH.** Anahtarınız yoksa oluşturun ve parola verin. Ardından
   [examples/laptop/ssh_config](examples/laptop/ssh_config) içeriğini `~/.ssh/config` dosyasına ekleyip yer tutucuları
   değiştirin.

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
   docker info --format '{{.Name}}'    # masaüstünün adını yazar
   ```

3. **Laptop: varsa yerel daemon'u kapatın.** Soketi de kapatın, çünkü servisi yeniden başlatabilir. Bu komut laptopta
   çalışan container'ları durdurur.

   ```bash
   sudo systemctl disable --now docker.service docker.socket
   ```

4. **Masaüstü: güvenliğini sağlayın** *(önerilir)*. [docs/securing-the-desktop.md](docs/securing-the-desktop.md) dosyasını sırayla izleyin: yalnızca
   anahtarla SSH, yalnızca Tailscale üzerinden SSH, container portları loopback'te. Kendinizi dışarıda bırakmamanız için
   gereken adımlar da oradadır.

Yerel daemon'a dönmek için `docker context use default` çalıştırıp yerel servisi başlatın.

## İçindekiler

| Yol | Makine | Amaç |
| --- | --- | --- |
| [docs/securing-the-desktop.md](docs/securing-the-desktop.md) | ikisi | Tehdit modeli, sshd, ufw, grants, rootless Docker |
| [docs/pitfalls.md](docs/pitfalls.md) | ikisi | Uzak daemon ile farklı davranan şeyler |
| [examples/laptop/](examples/laptop/) | laptop | SSH ayarı, zram, swappiness, temizlik zamanlayıcısı |
| [examples/desktop/](examples/desktop/) | masaüstü | sshd ek dosyası, portları loopback'te açan `daemon.json` |
| [bin/mcp-desktop-run](bin/mcp-desktop-run) | masaüstü | MCP sunucusunu yalnızca kendi sırlarıyla çalıştırır |
| [bin/cache-cleanup](bin/cache-cleanup) | laptop | Büyüyen geliştirici önbelleklerini temizler; varsayılan olarak yalnızca listeler |
| [skills/create-desktop-mcp/](skills/create-desktop-mcp/SKILL.md) | laptop | MCP sunucularını bu yolla ekleyen Claude Code skill'i |

## İsteğe bağlı kısımlar

### Masaüstünde MCP sunucuları

stdio kullanan MCP sunucuları SSH üzerinden çalışır. Böylece laptopun belleği boşta kalır ve token'lar laptopun diskine
yazılmaz. [bin/mcp-desktop-run](bin/mcp-desktop-run) dosyasını masaüstünde `PATH` içindeki bir dizine kurun, sonra laptopta:

```bash
claude mcp add --scope user AD -- ssh -T -o BatchMode=yes desktop 'mcp-desktop-run AD -- KOMUT'
```

Sırlar masaüstünde, izni 600 olan `~/.config/mcp-desktop/AD.env` dosyasında durur. Skill'i kullanmak için
`skills/create-desktop-mcp` dizinini `~/.claude/skills/` içine kopyalayın.

### Önbellek temizliği

```bash
bin/cache-cleanup             # yalnızca ne yapacağını listeler
bin/cache-cleanup --delete    # uygular
```

uv, npm, pnpm, pip, yay, küçük resimler ve üç tarayıcıyı kapsar. Sınırlar ve daha fazlasını silen seçenekler `--help`
çıktısındadır. [Zamanlayıcı](examples/laptop/cache-cleanup.timer), [servisi](examples/laptop/cache-cleanup.service) her hafta
**`--delete` ile** çalıştırır; önce yalnızca listeleyen çıktıyı okuyun. Betiğin `~/.local/bin` içinde olması beklenir.

```bash
cp examples/laptop/cache-cleanup.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now cache-cleanup.timer
```

### Bellek

[zram-generator.conf](examples/laptop/zram-generator.conf), RAM'de RAM boyutu kadar sıkıştırılmış takas alanı açar. Bu boyut
alanın tutabileceği en fazla veridir; baştan ayrılan bellek değildir. [99-zram.conf](examples/laptop/99-zram.conf)
`vm.swappiness` değerini 80 yapar. Çekirdek belgeleri, bellekteki takas alanı için
[100'ün üzerindeki değerlerin düşünülebileceğini](https://docs.kernel.org/admin-guide/sysctl/vm.html#swappiness) söyler;
daha yüksek bir değer size daha uygun olabilir.

## Sorun giderme

| Belirti | Kontrol |
| --- | --- |
| `Cannot connect to the Docker daemon at unix:///var/run/docker.sock` | Yerel context seçili: `docker context use desktop` |
| Yanlış daemon yanıt veriyor | `docker context show` ve `echo $DOCKER_HOST`; değişken önceliklidir |
| `error during connect ... exit status 255` | SSH başarısız. Asıl mesaj satırın sonundadır; `ssh desktop true` deneyin |
| `Permission denied (publickey)` | `ssh -v -S none desktop`; anahtar masaüstündeki `~/.ssh/authorized_keys` içinde mi? |
| `docker.sock` için `permission denied` | Masaüstü kullanıcısı `docker` grubunda değil ya da bağlantı daha eski: `ssh -O exit desktop` |
| SSH üzerinden `docker: command not found` | Uzak `PATH`: `ssh desktop 'command -v docker'` |
| Uykudan sonra komutlar takılıyor | `ssh -O exit desktop` |
| Her komut yavaş | `ssh -O check desktop` çıktısı `Master running` olmalı |
| Container içinde dosyalar yok | [Bind mount'lar masaüstünün dosyalarını kullanır](docs/pitfalls.md#bind-mounts-use-the-desktops-files) |
| `localhost:PORT` yanıt vermiyor | [Yayımlanan portlar masaüstünde açılır](docs/pitfalls.md#published-ports-open-on-the-desktop) |

## Hız

Referans laptopta, paylaşılan bağlantı üzerinden tek bir `docker ps` 0,13 sn sürdü. Bu tek bir ölçümdür, kıyaslama testi
değildir. Sonucu ağınız belirler.

## Lisans

[MIT](LICENSE)
