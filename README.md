# ArchiveBox Hub

Run shared services from [abx-plugins](https://github.com/ArchiveBox/abx-plugins)
behind nginx and Let's Encrypt. The hub discovers each installed plugin's
`abx_plugins/plugins/<name>/hub/docker-compose.yml`, starts its containers, and
generates a homepage and [Gatus](https://github.com/TwiN/gatus) status page from
the enabled services. Changing `HUB_BASE_URL` or installing a new hub plugin
updates the URLs and checks on restart.

## Initial setup

Use a Linux server with Docker Engine and Docker Compose v2.24+ (or v5), a public
DNS hostname pointing directly at it, and inbound TCP 80, 443 and the enabled
service ports allowed through the firewall. Allow at least 4 GiB RAM for
TLSNotary plus the OS; optional LocalAI models need additional memory and disk.
TLSNotary's verifier currently requires amd64 or Docker's amd64 emulation.

```bash
git clone https://github.com/ArchiveBox/archivebox-hub /opt/archivebox.hub
cd /opt/archivebox.hub
echo 'HUB_BASE_URL=https://hub.archivebox.io' >> .env
docker compose up
```

Replace `hub.archivebox.io` with your own hostname. The first start builds the
small hub controller, downloads service images, creates a persistent TLSNotary
signing key, and obtains a Let's Encrypt certificate. Subsequent starts preserve
the key, certificates, status history and caches under `data/`. Set `ACME_EMAIL`
in `.env` to register a contact address with Let's Encrypt.

```text
[+] Starting ArchiveBox hub server...
    + Nginx gateway listening on https://hub.archivebox.io
    + Favicon listening on https://hub.archivebox.io:5783
    + Status listening on https://hub.archivebox.io:5780
    + TLSNotary listening on https://hub.archivebox.io:5781
```

Open the hub homepage for service links and embedded status. For background
operation, use `docker compose up -d`. Inspect the controller and plugin services:

```bash
docker compose exec hub archivebox-hub --version
docker compose exec hub archivebox-hub status
docker compose logs -f hub nginx
```

`docker compose exec` runs in an existing container and has no `--rm` option.
Use `docker compose run --rm --no-deps hub archivebox-hub --version` for a
one-off container.

## Services

| Plugin | Default endpoint | Purpose |
| --- | --- | --- |
| `statuspage` | `https://HOST:5780` | Generated Gatus uptime and response-time history |
| `tlsnotary` | `https://HOST:5781` | TLSNotary verifier, signing gateway and receipt viewer |
| `favicon` | `https://HOST:5783` | [besticon](https://github.com/mat/besticon) with a persistent nginx icon cache |
| `localai` | `https://HOST:5784` | Optional [LocalAI](https://github.com/mudler/LocalAI) inference API |
| `proxy` | `127.0.0.1:5785` | Optional shared [ArchiveBox Proxy](https://github.com/ArchiveBox/archivebox-proxy) cache |
| `search_backend_sonic` | `127.0.0.1:5786` | Optional Sonic deployment example |
| `tailscale` | Tailnet | Optional Tailscale exit node and private proxy access |

The default enables every installed hub plugin with services outside an optional
Compose profile. Use `HUB_PLUGINS=statuspage,tlsnotary,favicon` to limit discovery.
Use `HUB_PROFILES=localai,proxy,tailscale` to enable optional services. Include
`proxy` when enabling `tailscale`. See `.env.example` for configuration.

Point existing clients at these endpoints:

- TLSNotary: set `TLSNOTARY_VERIFIER_URL=https://HOST:5781`, enable
  `TLSNOTARY_ENABLED`, and set `TLSNOTARY_TRUSTED_KEY` to the public key returned
  by `/key`, obtained over a trusted connection. Preserve your old signing key
  when migrating an existing service.
- Favicon: set `FAVICON_PROVIDER=https://HOST:5783/icon?url={}&size=64` to use
  the hub's besticon service instead of the default Google fallback.
- LocalAI: set `LOCALAI_API_KEY` before enabling its profile, install a model in
  LocalAI, then configure an OpenAI-compatible client to use
  `https://HOST:5784/v1` with that key and the installed model name. Model storage
  persists in the plugin's `data/` directory. OpenCode and Stagehand support
  compatible endpoints; clients requiring other API protocols need their own
  supported LocalAI integration.
- Sonic: enable `search_backend_sonic` and set `SONIC_CHANNEL__AUTH_PASSWORD`.
  This is an infrastructure example only. Cross-server search still needs
  server ownership/permalinks and remote snapshot URL/UUID handling throughout
  ArchiveBox's UI, CLI and API. See the plugin's `hub/README.md`.

The proxy uses a 24-hour cache TTL, disables recording and archive replay, and
keys entries on all end-to-end request headers, including Cookie and
Authorization. Header-respecting mode rejects private/no-store and Set-Cookie
responses, including previously stored entries. It blocks private upstream
addresses. The unauthenticated proxy binds only to host loopback; use Tailscale
or an SSH tunnel for remote workers. Export and trust its public CA before
proxying HTTPS:

```bash
docker compose -p archivebox-hub-plugins -f data/compose.json exec -T proxy \
  archivebox-proxy --data /data --export-ca > proxy-ca.pem
HTTPS_PROXY=http://127.0.0.1:5785 curl --cacert proxy-ca.pem https://news.ycombinator.com/
```

## Tailscale

Enable `HUB_PROFILES=proxy,tailscale` and configure the Tailscale plugin's auth
settings before restarting. Its persisted identity joins your tailnet and
advertises an exit node. Approve exit-node routes in the Tailscale admin console
and allow the intended users in your tailnet policy. The private proxy is
available on the hub's Tailscale address at port 5785; clients can use it without
selecting the hub as their exit node. Exit-node routing and HTTP proxy caching
are separate choices. See the plugin's `hub/README.md` for enrollment and client
commands.

To route a personal ArchiveBox server's archiving traffic through the hub exit
node, use this **17-line** `docker-compose.yml` on that server. Set `TS_AUTHKEY`
and `HUB_EXIT_NODE` (the approved hub's Tailscale name or IP) in its environment:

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

Open `http://localhost:5797` for ArchiveBox. Ports belong on the Tailscale
container because ArchiveBox shares its network namespace. Tailscale also
supplies DNS through the selected exit node. This routes traffic through the
hub; configure `HTTP_PROXY`/`HTTPS_PROXY` separately to use its HTTP cache.

## Ingress and plugin discovery

The controller uses the installed `abx_plugins.get_plugins_dir()` API. It copies
packaged hub assets into `data/plugins/<plugin>/hub/`, preserves runtime state,
and asks Docker Compose to resolve each enabled fragment. Standard Compose
`profiles`, `ports`, `networks`, `volumes`, and OCI title/source labels provide
the deployment information; there is no second plugin manifest.

An HTTP service declares a long-form Compose port with `app_protocol: http`,
its container `target`, and a stable `published` port. nginx terminates TLS on
that port and preserves the upstream's root path and WebSockets. Plugins can
therefore use services that do not support subpaths. Ports 5780–5784 and
5790–5799 are published by the supplied gateway; 5785–5789 are reserved for
private TCP services. New HTTP plugins should choose a free port in 5790–5799.
Duplicate service names and ports fail before startup. Only HTTP entrypoint
services join the gateway network; TLSNotary's verifier remains isolated.

Gatus checks public HTTP endpoints at their advertised URLs. Authenticated
LocalAI uses a TCP connection check; private TCP services are checked inside
the Docker network. These connection checks measure reachability, not inference
correctness or search results. Gatus retains its SQLite history under the
statuspage plugin's `data/`. The homepage's `services.json` and Gatus's config
are regenerated together; do not edit the generated copies.

The controller mounts the Docker socket to launch plugin containers. Treat
installed plugins as trusted server code: they have Compose-level access to
the Docker host. The checkout is mounted at the same absolute path inside the
controller so Docker bind mounts resolve correctly. Always `cd` into the
checkout before invoking Compose.

Each service keeps its dedicated port. To additionally serve it on its own
domain, set its URL in `.env`; the same nginx route then listens on port 443
for that hostname, and Let's Encrypt includes it in the hub certificate:

```dotenv
HUB_BASE_URL=https://hub.archivebox.io
HUB_SERVICE_URLS={"tlsnotary":"https://tlsnotary.archivebox.io","favicon":"https://favicon.archivebox.io"}
```

Both `https://hub.archivebox.io:5781` and `https://tlsnotary.archivebox.io`
reach TLSNotary. Point every configured hostname's DNS at this hub and allow
port 80 for certificate validation. The domain handling reuses the port routes
and adds fewer than 100 lines of code.

For Cloudflare Tunnel, copy the commented `argo` service in `docker-compose.yml`,
set `HUB_TLS=off` and `HUB_BIND=127.0.0.1`, and create your own tunnel credentials.
The example follows the checked-in Cabbage production cloudflared service.
A tunnel routes hostnames, so give root-only services separate hostnames and
set their advertised URLs in `.env`:

```dotenv
HUB_BASE_URL=https://hub.yourdomain.com
HUB_TLS=off
HUB_BIND=127.0.0.1
HUB_SERVICE_URLS={"statuspage":"https://status.hub.yourdomain.com","tlsnotary":"https://tlsnotary.hub.yourdomain.com","favicon":"https://icons.hub.yourdomain.com"}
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

For local development, use `HUB_BASE_URL=http://hub.localhost` and `HUB_TLS=off`.
Public status checks require a hostname reachable from the Gatus container;
`.localhost` addresses resolve to that container rather than your host.

## Upgrades and migration

Back up `.env` and `data/`, especially TLSNotary's signing key, the proxy CA,
Tailscale identity and status history. To refresh the controller and installed
plugin library, set `ABX_PLUGINS_REF` to a reviewed abx-plugins commit or tag:

```bash
git pull --ff-only
docker compose build --pull hub
docker compose up -d --force-recreate hub nginx
```

The hub uses a separate Compose project named `<project>-plugins` for discovered
services. `docker compose down` gracefully removes them with the controller;
`docker compose exec hub archivebox-hub down` also removes their containers.
Neither command deletes bind-mounted data. Abruptly killing the controller does
not stop sibling containers; inspect them with
`docker compose -p archivebox-hub-plugins -f data/compose.json ps`.

When migrating the existing TLSNotary service, copy its `state/signing.pem` into
`data/plugins/tlsnotary/hub/state/signing.pem` with its existing owner/mode before
the first start, and keep its trusted public key unchanged. Retain the old
hostname through your ingress configuration until clients have switched. This
repository does not change the deployed `tlsnotary.archivebox.io` service or its
DNS automatically.

The hub discovers new plugin deployments after rebuilding and restarting. It
regenerates routes, homepage links and status checks; it never regenerates
existing signing keys or deletes plugin data on upgrades.
