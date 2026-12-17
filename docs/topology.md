# Homelab Network & Pangolin Topology

Authoritative reference for AI agents operating `/opt/pfsense-pangolin`. Always run `bin/net-audit` to compare live state against this topology.

## Site-to-Site WireGuard Mesh

```mermaid
flowchart LR
    subgraph RNG["Ringatan (rng) · 10.10.0.0/24"]
        PFS_RNG["pfs.rng.aldervall.se\n10.10.0.1 · WAN 212.85.82.86"]
        RNG_SVC["10.10.0.21\npfSense MCPs :3101-3103\nSmall Hours · Trail · Sharkord\nNewt sal-rng-prx (#34)"]
    end

    subgraph LFG["Leafgrove (lfg) · 10.10.1.0/24 + VLAN99"]
        PFS_LFG["pfs.lfg.aldervall.se\n10.10.1.1 · WAN 213.64.127.33"]
        PANGOLIN["10.10.1.3 (alpine-docker)\nPangolin · Traefik · Headscale\nLocal #45 Aldervall · Newt #49 sal-lfg-prx"]
    end

    subgraph BRO["BRON (bro) · 10.10.2.0/24"]
        PFS_BRO["pfs.bro.aldervall.se\n10.10.2.1 · WAN 83.252.44.17"]
        BRO_SVC["Newt vas-bro-prx (#37)"]
    end

    PFS_RNG <-->|"tun_wg0 · 10.6.210.0/30\nMTU 1440 · keepalive 25s"| PFS_LFG
    PFS_RNG <-->|"tun_wg1↔tun_wg0 · 10.6.211.0/30\nMTU 1440 · keepalive 25s"| PFS_BRO
    PFS_LFG <-->|"tun_wg1 · 10.6.212.0/30\nMTU 1440 · keepalive 25s"| PFS_BRO
```

### Site Inventory

| Code | Site | Firewall Hostname | LAN / Routed Subnets | WAN IP | pfSense MCP |
|---|---|---|---|---|---|
| `rng` | Ringatan (Sala) | `pfs.rng.aldervall.se` | `10.10.0.0/24` | `212.85.82.86` | `pfsense-rng` (`10.10.0.21:3101`) |
| `lfg` | Leafgrove | `pfs.lfg.aldervall.se` | `10.10.1.0/24`, `10.10.99.0/24` (toward RNG) | `213.64.127.33` | `pfsense-lfg` (`10.10.0.21:3102`) |
| `bro` | BRON | `pfs.bro.aldervall.se` | `10.10.2.0/24` | `83.252.44.17` | `pfsense-bro` (`10.10.0.21:3103`) |

> Note: LFG also hosts isolated VLANs (`10.10.200.0/24` Airbnb and `192.168.100.0/24` GoranLAN are restricted to internet-only via `!RFC1918_Tailscale`, plus `10.10.21.0/24` IPCAM), and BRO hosts `10.10.22.0/24`, `10.10.102.0/24`, `10.10.122.0/24` — these are not in WG AllowedIPs.

### WireGuard Tunnel & Peer Matrix

| Link | Local Tunnel & Interface | Tunnel CIDR | Peer Endpoint | Listen / Peer Port | MTU | Keepalive |
|---|---|---|---|---|---|---|
| RNG → LFG | `tun_wg0` (`opt1`) | `10.6.210.1/30` | `lfg.aldervall.se` | `51820` → `51821` | `1440` | `25s` |
| LFG → RNG | `tun_wg0` (`opt7`) | `10.6.210.2/30` | `pfs.rng.aldervall.se` *(see note below)* | `51821` → `51820` | `1440` | `25s` |
| RNG → BRO | `tun_wg1` (`opt2`) | `10.6.211.1/30` | `bron.aldervall.se` | `51821` → `51821` | `1440` | `25s` |
| BRO → RNG | `tun_wg0` (`opt4`) | `10.6.211.2/30` | `rng.aldervall.se` *(see note below)* | `51821` → `51821` | `1440` | `25s` |
| LFG → BRO | `tun_wg1` (`opt8`) | `10.6.212.1/30` | `bron.aldervall.se` | `51822` → `51822` | `1440` | `25s` |
| BRO → LFG | `tun_wg1` (`opt5`) | `10.6.212.2/30` | `lfg.aldervall.se` | `51822` → `51822` | `1440` | `25s` |

> [!WARNING]
> **Pending Cloudflare DNS fix (`rng.aldervall.se`):** Currently, `rng.aldervall.se` hits Cloudflare's `*.aldervall.se` wildcard (`213.64.127.33`, LFG), while `pfs.rng.aldervall.se` points to `212.85.82.86` (RNG).
> Once you add a DNS-only (`proxy: false`) Cloudflare `A` record **`rng.aldervall.se → 212.85.82.86`**:
> 1. Switch `LFG tun_wg0` peer 0 endpoint from `pfs.rng.aldervall.se` to `rng.aldervall.se`.
> 2. Add local DNS override `pfs.rng.aldervall.se → 10.10.0.1` on LFG.

## Split-Horizon DNS & Tailscale Invariants

| Hostname | `rng` | `lfg` | `bro` | Why |
|---|---|---|---|---|
| `pfs.rng.aldervall.se` | `10.10.0.1` | *(withheld until `rng.aldervall.se` A record)* | `10.10.0.1` | Direct WebGUI over WG; never override a host used as a WG endpoint. |
| `pfs.lfg.aldervall.se` | `10.10.1.1` | `10.10.1.1` | `10.10.1.1` | Direct WebGUI over WG. |
| `pfs.bro.aldervall.se` | `10.10.2.1` | `10.10.2.1` | `10.10.2.1` | Direct WebGUI over WG. |
| `pangolin.aldervall.se` | `10.10.1.3` | `10.10.1.3` | `10.10.1.3` | Direct Pangolin dashboard over WG. |
| `pangolin-api.aldervall.se` | `10.10.1.3` | `10.10.1.3` | `10.10.1.3` | Required so API requests hit Traefik's `lan-only` allowlist (`10.10.0.0/16`). |
| `hs.aldervall.se` | *(public)* | `10.10.1.3` | *(public)* | Kept public on `rng` & `bro` so Tailscale remains an out-of-band backup if WG goes down. |

- **Symmetric No-NAT:** All 6 WG links have `nonat: true` rules at the top of the hybrid outbound NAT table so sites see real LAN source IPs (important for Login Protection / sshguard).
- **Tailscale `accept-dns=false`:** Must remain disabled on all three pfSense boxes (`tailscale debug prefs | grep CorpDNS` → `false`) so Headscale never hijacks `/etc/resolv.conf` or WireGuard endpoint resolution.

## Pangolin Reverse Proxy (`10.10.1.3`)

- **Traefik dynamic config:** `/home/docker/pangolin/config/traefik/dynamic_config.yml` (managed via `pangolin/traefik-config.sh`).
- **Integration API:** `https://pangolin-api.aldervall.se/v1` (container port `3003`, Traefik `int-api-router` behind `lan-only` allowlist `10.10.0.0/16` + `100.64.0.0/10`).
- **Primary Org:** `aldervall`
  - **Local site:** `#45 Aldervall` (`type: local`, runs directly on `10.10.1.3` — use for `10.10.1.x` / LFG services and WG-reachable services where Newt isn't needed).
  - **Online Newt sites:** `#34 sal-rng-prx` (`10.10.0.x`), `#49 sal-lfg-prx` (`10.10.1.x`), `#37 vas-bro-prx` (`10.10.2.x`), `#38 hal-saq-prx`, `#60 sal-trg-prx`, `#64 skognet`.
  - **Secondary Orgs:** `bingeit-vip` (site `#63 watch.bingeit.vip`), `skogai` (`#47` offline WSL), `skogai2` (`#61` offline podman), `test` (`0` sites, `12` clients).
- **Resource modes:** `mode=inference` resources (`ai`, `portal`, `twogpus`) are AI Inference Gateway endpoints and legitimately have `targets=[]`.
