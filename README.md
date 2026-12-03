<div align="center">

<img src="https://github.com/ArchiveBox/archivebox-proxy/releases/download/v0.1.0/archive.png" width="76" alt="ArchiveBox" />

# ArchiveBox Hub

**Shared services for your ArchiveBox servers and capture workers.**

TLSNotary · Favicons · LocalAI · Proxy · Sonic · Gatus · Tailscale

[Get started](#initial-setup) · [Services](#services) · [Tailscale setup](#tailscale) · [Ports & domains](#ingress-and-plugin-discovery)

[![MIT License](https://img.shields.io/badge/license-MIT-92294d)](LICENSE)
[![Docker Compose](https://img.shields.io/badge/deploy-Docker_Compose-2563eb)](docker-compose.yml)
[![abx-plugins](https://img.shields.io/badge/powered_by-abx--plugins-92294d)](https://github.com/ArchiveBox/abx-plugins)

</div>

[![ArchiveBox Servers A, B, and C connect to one ArchiveBox Hub and its shared plugins.](https://raw.githubusercontent.com/ArchiveBox/archivebox-hub/d6d8f67be5ee13317a169702028cb6c83ca0466d/assets/overview.svg)](assets/overview.svg)

- 📦 **Plugin-owned services:** discovered from `abx_plugins/plugins/<name>/hub/docker-compose.yml` in the installed [abx-plugins](https://github.com/ArchiveBox/abx-plugins) library.
- 🔒 **HTTPS ingress:** nginx + Let's Encrypt, dedicated service ports, optional separate domains, and WebSocket support.
- 📊 **Automatic status page:** service URLs, GitHub links, and [Gatus](https://github.com/TwiN/gatus) checks generated from the enabled deployments.
- 🌐 **Private worker access:** Tailscale exit node and a shared proxy cache for repeated crawls.

## Initial setup

**Linux · Docker Engine · Compose v2.24+ or v5**

```bash
git clone https://github.com/ArchiveBox/archivebox-hub /opt/archivebox.hub
cd /opt/archivebox.hub
echo 'HUB_BASE_URL=https://hub.archivebox.io' >> .env
docker compose up
```

- **Use your hostname:** replace `hub.archivebox.io`; point its DNS directly at the server.
- **Open ports:** TCP 80, 443, and the enabled public service ports.
- **Reserve memory:** at least 4 GiB for TLSNotary plus the OS; LocalAI models need additional RAM and disk. TLSNotary currently needs amd64 or Docker's amd64 emulation.
- **First start:** builds the controller, pulls images, creates a persistent signing key, and obtains a certificate. Set `ACME_EMAIL` in `.env` for the Let's Encrypt contact address.
- **Keep it running:** use `docker compose up -d`. Keys, certificates, history, and caches persist under `data/`.

```text
[+] Starting ArchiveBox hub server...
    + Nginx gateway listening on https://hub.archivebox.io
    + Favicon listening on https://hub.archivebox.io:5783
    + Gatus listening on https://hub.archivebox.io:5780
    + TLSNotary listening on https://hub.archivebox.io:5781
```

**🖥️ The hub, running in Docker** — service links and an embedded status page.

[![Running ArchiveBox Hub homepage with Favicon, Gatus, TLSNotary, and embedded Gatus checks.](assets/screenshots/hub.jpg)](assets/screenshots/hub.jpg)

<sub>Real local deployment on `walnut.local`, captured December 3, 2026. Screenshots retain the recorded startup/check history.</sub>

```bash
docker compose exec hub archivebox-hub --version
docker compose exec hub archivebox-hub status
docker compose logs -f hub nginx
```

<details>
<summary>One-off CLI container</summary>

```bash
docker compose run --rm --no-deps hub archivebox-hub --version
```

`exec` uses an existing container; `run --rm` creates and removes a one-off container.

</details>

## Services

| Service | Endpoint | What it provides |
| --- | --- | --- |
| 📊 `gatus` | `https://HOST:5780` | Gatus uptime and response-time history |
| 🔏 `tlsnotary` | `https://HOST:5781` | Verifier, signing gateway, and receipt viewer |
| 🖼️ `favicon` | `https://HOST:5783` | [besticon](https://github.com/mat/besticon) with persistent nginx caching |
| 🧠 `localai` | `https://HOST:5784` | Optional [LocalAI](https://github.com/mudler/LocalAI) inference API |
| ⚡ `proxy` | `127.0.0.1:5785` / tailnet | Optional [ArchiveBox Proxy](https://github.com/ArchiveBox/archivebox-proxy) cache |
| 🔎 `search_backend_sonic` | `127.0.0.1:5786` | Optional shared-index deployment example |
| 🌐 `tailscale` | Tailnet | Optional exit node and private proxy access |

- **Defaults:** every installed hub plugin with services outside an optional Compose profile.
- **Choose plugins:** `HUB_PLUGINS=gatus,tlsnotary,favicon`.
- **Enable optional services:** `HUB_PROFILES=localai,proxy,tailscale`; include `proxy` with `tailscale`.
- **All settings:** [.env.example](.env.example).

**🔏 TLSNotary — the verification UI, served by the hub**

[![TLSNotary homepage running behind the hub, with local receipt and response file selection.](assets/screenshots/tlsnotary.jpg)](assets/screenshots/tlsnotary.jpg)

- Set `TLSNOTARY_VERIFIER_URL=https://HOST:5781` and enable `TLSNOTARY_ENABLED`.
- Set `TLSNOTARY_TRUSTED_KEY` to the public key returned by `/key`, obtained over a trusted connection.
- Preserve the existing signing key when migrating a verifier.

<details>
<summary>▶️ TLSNotary's interactive protocol guide</summary>

[![TLSNotary's built-in interactive guide showing the client, website server, verifier, and assembled signature package.](assets/screenshots/tlsnotary-protocol.jpg)](assets/screenshots/tlsnotary-protocol.jpg)

The running UI includes a playable, scrubbable explanation of the TLSNotary exchange. This screenshot shows the educational guide, not a newly captured proof.

</details>

**🖼️ Favicon lookup + 📊 service status**

<table>
<tr>
<td width="50%"><a href="assets/screenshots/favicon.jpg"><img src="assets/screenshots/favicon.jpg" alt="Running besticon service showing icons discovered on github.com." width="100%" /></a></td>
<td width="50%"><a href="assets/screenshots/status.jpg"><img src="assets/screenshots/status.jpg" alt="Running Gatus dashboard showing real checks for the hub's three default services." width="100%" /></a></td>
</tr>
<tr><td>Real GitHub icon discovery through besticon.</td><td>Generated checks, latency, and recorded uptime history.</td></tr>
</table>

- **Favicon:** set `FAVICON_PROVIDER=https://HOST:5783/icon?url={}&size=64` to replace the Google fallback.
- **Status:** public HTTP endpoints are checked at their advertised URLs. LocalAI gets a TCP reachability check; private TCP services are checked inside Docker. Gatus stores its SQLite history in the gatus plugin's `data/`.

<details>
<summary>🧠 Configure LocalAI</summary>

- Set `LOCALAI_API_KEY`, then enable the `localai` profile.
- Install a model in LocalAI; model storage persists in the plugin's `data/` directory.
- Point an OpenAI-compatible client at `https://HOST:5784/v1`, using that API key and model name.
- OpenCode and Stagehand support compatible endpoints; other API protocols need their supported LocalAI integration.

</details>

<details>
<summary>⚡ Share the proxy cache between workers</summary>

- **24-hour cache TTL**, recording and archive replay disabled.
- **Separate sessions:** cache keys include all end-to-end request headers, including Cookie and Authorization.
- **Respect upstream restrictions:** private/no-store and Set-Cookie responses are rejected, including previously stored entries.
- **Private access:** public upstream addresses only; the unauthenticated listener binds to host loopback. Use Tailscale or an SSH tunnel for remote workers.
- **HTTPS clients:** export and trust the proxy's public CA:

```bash
docker compose -p archivebox-hub-plugins -f data/compose.json exec -T proxy \
  archivebox-proxy --data /data --export-ca > proxy-ca.pem
HTTPS_PROXY=http://127.0.0.1:5785 curl --cacert proxy-ca.pem https://news.ycombinator.com/
```

</details>

<details>
<summary>🔎 Shared Sonic index example</summary>

- Enable `search_backend_sonic` and set `SONIC_CHANNEL__AUTH_PASSWORD`.
- This is an infrastructure example. Cross-server search still needs ownership/permalinks and remote snapshot URL/UUID handling in ArchiveBox's UI, CLI, and API.
- See the [Sonic hub README](https://github.com/ArchiveBox/abx-plugins/blob/main/abx_plugins/plugins/search_backend_sonic/hub/README.md).

</details>

## Tailscale

[![ArchiveBox shares a local Tailscale container's network and DNS; outbound traffic travels through the hub exit node to the internet. HTTP caching is configured separately.](assets/tailscale.svg)](assets/tailscale.svg)

**On the hub:**

- Enable `HUB_PROFILES=proxy,tailscale` and configure Tailscale enrollment.
- Approve the advertised exit node in the Tailscale admin console; allow the intended users in your tailnet policy.
- The proxy is reachable at the hub's Tailscale address on **port 5785**, even without selecting it as an exit node.
- Enrollment and worker commands: [Tailscale hub README](https://github.com/ArchiveBox/abx-plugins/blob/main/abx_plugins/plugins/tailscale/hub/README.md).

**On your personal ArchiveBox server — 17 lines:**

- Set `TS_AUTHKEY` and `HUB_EXIT_NODE` to the approved hub's Tailscale name or IP.
- Save this as `docker-compose.yml` and run `docker compose up -d`.

```yaml
services:
  tailscale:
    image: tailscale/tailscale:v1.106.3
    restart: unless-stopped
    environment: {TS_AUTHKEY: "${TS_AUTHKEY:?Set TS_AUTHKEY}", TS_EXTRA_ARGS: "--exit-node=${HUB_EXIT_NODE:?Set HUB_EXIT_NODE} --exit-node-allow-lan-access=false",
      TS_USERSPACE: "false", TS_ACCEPT_DNS: "true", TS_AUTH_ONCE: "true", TS_STATE_DIR: /var/lib/tailscale}
    volumes: ["./tailscale:/var/lib/tailscale"]
    devices: ["/dev/net/tun:/dev/net/tun"]
    cap_add: [NET_ADMIN]
    ports: ["127.0.0.1:5797:5797"]
    healthcheck: {test: [CMD, tailscale, status], interval: 5s, timeout: 5s, retries: 12}
  archivebox:
    image: archivebox/archivebox:latest
    restart: unless-stopped
    network_mode: service:tailscale
    depends_on: {tailscale: {condition: service_healthy, restart: true}}
    volumes: ["./data:/data"]
```

- **Open ArchiveBox:** `http://localhost:5797`.
- **Shared network:** publish ports on the Tailscale container; ArchiveBox uses `network_mode: service:tailscale`.
- **DNS and routing:** Tailscale supplies DNS through the selected exit node.
- **Optional caching:** set `HTTP_PROXY` / `HTTPS_PROXY` separately to use the hub's HTTP cache.

## Ingress and plugin discovery

**🔒 Dedicated ports, optional separate domains**

```dotenv
HUB_BASE_URL=https://hub.archivebox.io
HUB_SERVICE_URLS={"tlsnotary":"https://tlsnotary.archivebox.io","favicon":"https://favicon.archivebox.io"}
```

| Both URLs reach the same service | |
| --- | --- |
| `https://hub.archivebox.io:5781` | `https://tlsnotary.archivebox.io` |
| `https://hub.archivebox.io:5783` | `https://favicon.archivebox.io` |

- Point every configured hostname's DNS at the hub; allow port 80 for certificate validation.
- nginx keeps each dedicated port and adds port 443 for the service hostname.
- Let's Encrypt includes those hostnames in the hub certificate.
- Domain handling reuses the port routes in fewer than 100 added lines.

<details>
<summary>📦 How plugin discovery works</summary>

1. Find deployments through `abx_plugins.get_plugins_dir()`.
2. Copy packaged assets into `data/plugins/<plugin>/hub/`, preserving runtime state.
3. Resolve enabled Compose fragments using their standard profiles, ports, networks, volumes, and OCI title/source labels.
4. Generate nginx routes, homepage links, `services.json`, and Gatus checks together.

- HTTP entrypoints declare long-form `ports` with `app_protocol: http`, a container `target`, and stable `published` port.
- nginx preserves root paths and WebSockets for services that cannot run under subpaths.
- Public HTTP ports: **5780–5784** and **5790–5799**. Private TCP ports: **5785–5789**. New HTTP plugins should choose a free port in 5790–5799.
- Duplicate names/ports fail before startup. Only HTTP entrypoints join the gateway network; the TLSNotary verifier stays isolated.
- Generated files are refreshed on restart. Install new deployments by rebuilding the controller with an updated plugin revision.
- The controller mounts the Docker socket: installed plugins are trusted server code with Compose-level host access.
- Always `cd` into the checkout before using Compose; it is mounted at the same absolute path inside the controller.

</details>

<details>
<summary>☁️ Alternative: Cloudflare Tunnel</summary>

- Uncomment the `argo` service in [docker-compose.yml](docker-compose.yml), based on the checked-in Cabbage configuration.
- Create your own tunnel credentials; give root-only services separate hostnames.
- Set the advertised URLs and keep the local gateway on loopback:

```dotenv
HUB_BASE_URL=https://hub.yourdomain.com
HUB_TLS=off
HUB_BIND=127.0.0.1
HUB_SERVICE_URLS={"gatus":"https://status.hub.yourdomain.com","tlsnotary":"https://tlsnotary.hub.yourdomain.com","favicon":"https://icons.hub.yourdomain.com"}
```

```yaml
# etc/cloudflared/config.yml
tunnel: YOUR_TUNNEL_UUID
credentials-file: /etc/cloudflared/YOUR_TUNNEL_UUID.json
ingress:
  - hostname: hub.yourdomain.com
    service: http://nginx:80
  - hostname: status.hub.yourdomain.com
    service: http://nginx:5780
  - hostname: tlsnotary.hub.yourdomain.com
    service: http://nginx:5781
  - hostname: icons.hub.yourdomain.com
    service: http://nginx:5783
  - service: http_status:404
```

</details>

<details>
<summary>Local development and status checks</summary>

- Set `HUB_BASE_URL=http://hub.localhost` and `HUB_TLS=off` for local development.
- Gatus must resolve the advertised hostname to nginx. `.localhost` resolves inside each container; use a reachable hostname or a Docker network alias for container-to-gateway checks.
- The screenshots use the host's `walnut.local` name with the same Docker network alias on nginx. They show actual service responses and retained check history.
- TCP checks establish reachability; verify inference/search behavior separately.

</details>

## Upgrades and migration

**💾 Back up `.env` and `data/`** — especially the TLSNotary signing key, proxy CA, Tailscale identity, and status history.

- Set `ABX_PLUGINS_REF` to a reviewed abx-plugins commit or tag.
- Upgrading the initial `statuspage` deployment: stop the hub, move `data/plugins/statuspage` to `data/plugins/gatus`, and replace `statuspage` with `gatus` in `.env` to retain uptime history.
- Refresh the controller and installed library:

```bash
git pull --ff-only
docker compose build --pull hub
docker compose up -d --force-recreate hub nginx
```

- **Stop/remove containers:** `docker compose down` also removes the plugin containers through graceful controller shutdown.
- **Remove plugins directly:** `docker compose exec hub archivebox-hub down`.
- **Keep your data:** neither command deletes bind-mounted state; upgrades preserve signing keys and plugin data.
- **After an abrupt controller exit:** inspect remaining containers with `docker compose -p archivebox-hub-plugins -f data/compose.json ps`.

<details>
<summary>Migrate an existing TLSNotary service</summary>

- Copy `state/signing.pem` to `data/plugins/tlsnotary/hub/state/signing.pem` **before the first start**, retaining its owner/mode.
- Keep the trusted public key unchanged.
- Retain the old hostname through ingress until clients switch.
- Deployment and DNS changes are separate from cloning this repository; the existing public TLSNotary service is not changed automatically.

</details>
