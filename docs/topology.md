# Homelab Network & Pangolin Topology

Authoritative reference for AI agents operating `/opt/pfsense-pangolin`. Always run `bin/net-audit` to compare live state against this topology.

## Site-to-Site WireGuard Mesh

```mermaid
flowchart LR
    subgraph RNG["Ringatan (rng) · 10.10.0.0/24"]
        PFS_RNG["pfs.rng.aldervall.se\n10.10.0.1 · WAN 212.85.82.86"]
        RNG_SVC["10.10.0.21\npfSense MCPs :3101-3104\nSmall Hours · Trail · Sharkord\nNewt sal-rng-prx (#34)"]
    end

    subgraph LFG["Leafgrove (lfg) · 10.10.1.0/24 + VLAN99"]
        PFS_LFG["pfs.lfg.aldervall.se\n10.10.1.1 · WAN 213.64.127.33"]
        PANGOLIN["10.10.1.3 (alpine-docker)\nPangolin · Traefik · Headscale\nLocal #45 Aldervall · Newt #49 sal-lfg-prx"]
    end

    subgraph BRO["BRON (bro) · 10.10.2.0/24"]
        PFS_BRO["pfs.bro.aldervall.se\n10.10.2.1 · WAN 83.252.44.17"]
        BRO_SVC["Newt vas-bro-prx (#37)"]
    end

    subgraph SHQ["SHQ (shq) · 10.10.20.0/24"]
        PFS_SHQ["pfs.shq.aldervall.se\n10.10.20.1 · WAN 31.208.67.10"]
    end

    PFS_RNG <-->|"tun_wg0 · 10.6.210.0/30\nMTU 1440 · keepalive 25s"| PFS_LFG
    PFS_RNG <-->|"tun_wg1↔tun_wg0 · 10.6.211.0/30\nMTU 1440 · keepalive 25s"| PFS_BRO
    PFS_LFG <-->|"tun_wg1 · 10.6.212.0/30\nMTU 1440 · keepalive 25s"| PFS_BRO
    PFS_RNG <-->|"tun_wg2↔tun_wg0 · 10.6.213.0/30\nMTU 1440 · keepalive 25s"| PFS_SHQ
```

### Site Inventory

| Code | Site | Firewall Hostname | LAN / Routed Subnets | WAN IP | pfSense MCP |
|---|---|---|---|---|---|
| `rng` | Ringatan (Sala) | `pfs.rng.aldervall.se` | `10.10.0.0/24` | `212.85.82.86` | `pfsense-rng` (`10.10.0.21:3101`) |
| `lfg` | Leafgrove | `pfs.lfg.aldervall.se` | `10.10.1.0/24`, `10.10.99.0/24` (toward RNG) | `213.64.127.33` | `pfsense-lfg` (`10.10.0.21:3102`) |
| `bro` | BRON | `pfs.bro.aldervall.se` | `10.10.2.0/24` | `83.252.44.17` | `pfsense-bro` (`10.10.0.21:3103`) |
| `shq` | SHQ | `pfs.shq.aldervall.se` | `10.10.20.0/24` (+ `192.168.68.0/24` office, not in WG) | `31.208.67.10` (DHCP) | `pfsense-shq` (`10.10.0.21:3104`) |

> Note: LFG also hosts isolated VLANs (`10.10.200.0/24` Airbnb and `192.168.100.0/24` GoranLAN are restricted to internet-only via `!RFC1918_Tailscale`, plus `10.10.21.0/24` IPCAM), and BRO hosts `10.10.22.0/24`, `10.10.102.0/24`, `10.10.122.0/24` — these are not in WG AllowedIPs.

> **ZCOPE_LAN `192.168.1.0/24`** (since 2026-12-17 a Headscale subnet router: `zcp-prx`, tag:server, Docker LXC at ZCOPE on `192.168.1.11`, accept-routes on). Tailscale clients reach it directly. **RNG** routes it via Tailscale: `tailscale0` is assigned as `opt5` (TAILSCALE, no IP config) and one outbound NAT rule translates LAN → **any** destination out `tailscale0` to RNG's tailnet IP `100.64.0.27` (covers ZCOPE, tailnet nodes and Skogixlan; replaced the separate LÖVLUND/VPN_TAILSCALE/ZCOPE rules on 2026-12-17, when RNG's 36 frozen "Auto created rule" copies were also removed: hybrid mode generates those itself), because LAN-sourced traffic through the pfSense Tailscale package gets no replies (same for LFG→SHQ). **LFG** does the same: `tailscale0` = `opt9`, NAT to `100.64.0.13`; that rule must sit above LFG's older `RINGGATAN` outbound NAT rules on the `Tailscale` group (`TailscaleNetworks` ↔ any → `100.64.0.56`, an address no node holds anymore). BRO and SHQ have no route. newt (Pangolin site `sal-trg-prx`) stays at ZCOPE for publishing services through Pangolin later; the CIDR private resource is kept as a fallback (re-add LFG's static route via `PANGOLIN_SUBNET_GW`, RNG's via `WG_LFG_GW`). alpine-docker (10.10.1.3) reaches ZCOPE through its own `pangolin-subnet-router` container (`dev pangolin`). Headscale ACL has a rule allowing the site LANs + `192.168.1.0/24` as sources. `192.168.1.0/24` is a common home-router subnet; also hidden locally on 10.10.0.21 by the Docker network `incident-hub-dev_default` (192.168.0.0/20).

### WireGuard Tunnel & Peer Matrix

| Link | Local Tunnel & Interface | Tunnel CIDR | Peer Endpoint | Listen / Peer Port | MTU | Keepalive |
|---|---|---|---|---|---|---|
| RNG → LFG | `tun_wg0` (`opt1`) | `10.6.210.1/30` | `lfg.aldervall.se` | `51820` → `51820` | `1440` | `25s` |
| LFG → RNG | `tun_wg0` (`opt7`) | `10.6.210.2/30` | `rng.aldervall.se` | `51820` → `51820` | `1440` | `25s` |
| RNG → BRO | `tun_wg1` (`opt2`) | `10.6.211.1/30` | `brn.aldervall.se` | `51821` → `51821` | `1440` | `25s` |
| BRO → RNG | `tun_wg0` (`opt4`) | `10.6.211.2/30` | `rng.aldervall.se` | `51821` → `51821` | `1440` | `25s` |
| LFG → BRO | `tun_wg1` (`opt8`) | `10.6.212.1/30` | `brn.aldervall.se` | `51822` → `51822` | `1440` | `25s` |
| BRO → LFG | `tun_wg1` (`opt5`) | `10.6.212.2/30` | `lfg.aldervall.se` | `51822` → `51822` | `1440` | `25s` |
| RNG → SHQ | `tun_wg2` (`opt4`) | `10.6.213.1/30` | `shq.aldervall.se` | `51823` → `51823` | `1440` | `25s` |
| SHQ → RNG | `tun_wg0` (`opt2`) | `10.6.213.2/30` | `rng.aldervall.se` | `51823` → `51823` | `1440` | `25s` |

> **Interface and gateway naming (since 2026-12-17):** WG interfaces are `WG_<remote site>` and gateways `WG_<remote site>_GW`, using the site codes RNG, LFG, SHQ and **BRN** for BRON (in pfSense names and the WG endpoint `brn.aldervall.se`; the site code in the repo, MCP server `pfsense-bro` and webGUI name `pfs.bro.aldervall.se` still say `bro`). BRO's DDNS updates both `brn` and the legacy `bro` record; `bro.aldervall.se` can be dropped once nothing uses it. WireGuard tunnel descriptions are `<SITE> site-to-site`, peers `<SITE> site-to-site (endpoint <site>.aldervall.se)`. Per firewall: RNG `WG_LFG`/`WG_BRN`/`WG_SHQ`; LFG `WG_RNG`/`WG_BRN`; BRO `WG_RNG`/`WG_LFG`; SHQ `WG_RNG`. LFG's unused gateways (`VPN_Lan_Route`, `4G_DHCP`, `PIA_VPN_VLAN99_GW`, `PIA_VPN_ESTONIA_VPNV4`) and gateway group `WAN_Failover` were removed.

> **SHQ is a spoke linked to RNG only** (no LFG/BRO tunnels, not part of the split-horizon DNS parity matrix). SHQ is pfSense CE 2.9.1 (MCP runs with `CE_2_9_2`, same RESTAPI 2.11.1), webGUI is HTTPS with Let's Encrypt cert `pfs-shq-le` (ACME account `le-prod`, Cloudflare DNS-01 with its own token, renewal cron 03:16), MCP uses `https://pfs.shq.aldervall.se` with `extra_hosts` → `10.10.20.1` and CA bundle `certs/fw1-ca-bundle.pem`. SHQ Tailscale has `acceptroutes=on` (pushes `10.10.0.0/24` etc. via `tailscale0`); the WG static route `10.10.0.0/24 → WG_RNG_GW` overrides it, same as on BRO. `acceptdns` was turned off on 2026-12-17 (MagicDNS answered `pfs.rng` with `10.10.0.1`, which pulled the WG endpoint into Tailscale).

> **Port scheme (since 2026-12-17):** one UDP port per link, identical on both ends — RNG↔LFG `51820`, RNG↔BRO `51821`, LFG↔BRO `51822`, RNG↔SHQ `51823`. A new link takes the next free port. (LFG used to listen on 51821 because a now-deleted, disabled Headscale port forward held 51820.)

> **Endpoint naming (since 2026-12-17):** WG peers always use the public-only `<site>.aldervall.se` records (`rng`, `lfg`, `bro`, `shq` — explicit DNS-only A records in Cloudflare, never the `*.aldervall.se` wildcard, which points at LFG). `pfs.<site>.aldervall.se` is for the webGUI and gets split-horizon local overrides. Before 2026-12-17 BRO's `rng.aldervall.se` hit the wildcard (LFG) and only worked because RNG's keepalives made WireGuard roam to the right address.

> **Dynamic DNS (since 2026-12-17):** all four WANs are DHCP. Each pfSense has one enabled Cloudflare DDNS client, `<site>.aldervall.se` on WAN (DNS-only; BRO has two: `brn` and the legacy `bro`), with the zone ID as username and the same Cloudflare API token as its ACME cert, so rotate both together. Old `pfs.*`/`bron` DDNS entries are kept **disabled** so they cannot recreate the deleted public records. Before this, no endpoint name was auto-updated (entries pointed at `pfs.*`, `bron`, or RNG's disabled ANDROID interface).

## Split-Horizon DNS & Tailscale Invariants

| Hostname | `rng` | `lfg` | `bro` | Why |
|---|---|---|---|---|
| `pfs.rng.aldervall.se` | `10.10.0.1` | `10.10.0.1` | `10.10.0.1` | Direct WebGUI over WG; never override a host used as a WG endpoint. |
| `pfs.lfg.aldervall.se` | `10.10.1.1` | `10.10.1.1` | `10.10.1.1` | Direct WebGUI over WG. |
| `pfs.bro.aldervall.se` | `10.10.2.1` | `10.10.2.1` | `10.10.2.1` | Direct WebGUI over WG. |
| `pfs.shq.aldervall.se` | `10.10.20.1` | — | — | SHQ only links to RNG; SHQ itself also overrides `pfs.shq` and `pfs.rng`. |
| `pangolin.aldervall.se` | `10.10.1.3` | `10.10.1.3` | `10.10.1.3` | Direct Pangolin dashboard over WG. |
| `pangolin-api.aldervall.se` | `10.10.1.3` | `10.10.1.3` | `10.10.1.3` | Required so API requests hit Traefik's `lan-only` allowlist (`10.10.0.0/16`). |
| `hs.aldervall.se` | *(public)* | `10.10.1.3` | *(public)* | Kept public on `rng` & `bro` so Tailscale remains an out-of-band backup if WG goes down. |

- **Symmetric No-NAT:** All 6 WG links have `nonat: true` rules at the top of the hybrid outbound NAT table so sites see real LAN source IPs (important for Login Protection / sshguard).
- **No public `pfs.*` records:** the `pfs.<site>` names exist only as local overrides on the firewalls and via Headscale split DNS (`dns.nameservers.split`: `<site>.aldervall.se` → that site's pfSense resolver, for rng/lfg/bro/shq). Off-net they do not resolve at all (the `*.aldervall.se` wildcard does not cover names below existing `<site>.aldervall.se` records). No pfSense exposes its webGUI on WAN; reach is LAN, site-to-site WG, and Tailscale subnet routes. MCP containers use `extra_hosts`.
- **Tailscale `accept-dns=false`:** Must remain disabled on all three pfSense boxes (`tailscale debug prefs | grep CorpDNS` → `false`) so Headscale never hijacks `/etc/resolv.conf` or WireGuard endpoint resolution.

## Pangolin Reverse Proxy (`10.10.1.3`)

- **Traefik dynamic config:** `/home/docker/pangolin/config/traefik/dynamic_config.yml` (managed via `pangolin/traefik-config.sh`).
- **Integration API:** `https://pangolin-api.aldervall.se/v1` (container port `3003`, Traefik `int-api-router` behind `lan-only` allowlist `10.10.0.0/16` + `100.64.0.0/10`).
- **Primary Org:** `aldervall`
  - **Local site:** `#45 Aldervall` (`type: local`, runs directly on `10.10.1.3` — use for `10.10.1.x` / LFG services and WG-reachable services where Newt isn't needed).
  - **Online Newt sites:** `#34 sal-rng-prx` (`10.10.0.x`), `#49 sal-lfg-prx` (`10.10.1.x`), `#37 vas-bro-prx` (`10.10.2.x`), `#38 hal-saq-prx`, `#60 sal-trg-prx`, `#64 skognet`.
  - **Secondary Org:** `bingeit-vip` (site `#63 watch.bingeit.vip`).
- **Resource modes:** `mode=inference` resources (`ai`, `portal`, `twogpus`) are AI Inference Gateway endpoints and legitimately have `targets=[]`.
