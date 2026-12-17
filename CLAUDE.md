# CLAUDE.md

Workspace instructions for Claude Code in `/opt/pfsense-pangolin`. Also read `AGENTS.md` for detailed pfSense conventions, Kea DHCP notes, and PHP 8.x rules.

## Infrastructure & Site Codes

| Site | Firewall | LAN | pfSense MCP |
|---|---|---|---|
| Ringatan (`rng`) | `pfs.rng.aldervall.se` (10.10.0.1) | `10.10.0.0/24` | `pfsense-rng` (`10.10.0.21:3101`) |
| Leafgrove (`lfg`) | `pfs.lfg.aldervall.se` (10.10.1.1) | `10.10.1.0/24` + `10.10.99.0/24` | `pfsense-lfg` (`10.10.0.21:3102`) |
| BRON (`bro`) | `pfs.bro.aldervall.se` (10.10.2.1) | `10.10.2.0/24` | `pfsense-bro` (`10.10.0.21:3103`) |
| SHQ (`shq`) | `pfs.shq.aldervall.se` (10.10.20.1) | `10.10.20.0/24` | `pfsense-shq` (`10.10.0.21:3104`) |

Pangolin reverse proxy runs on `10.10.1.3` (`pangolin.aldervall.se`, Integration API at `https://pangolin-api.aldervall.se/v1`).

## Available MCP Servers & CLI Tools

- **MCP servers** (configured in `.mcp.json`, loaded with `./start.sh`):
  - `pfsense-rng`, `pfsense-lfg`, `pfsense-bro`, `pfsense-shq`: pfSense REST API MCP servers for each site (SHQ is reached over its WireGuard link to RNG only).
  - `pangolin`: stdio MCP server (`pangolin/mcp_server.py`) wrapping the Pangolin Integration API (`/v1`), including `audit_org`, `list_*`, `get_*`, `create_*`, `update_*`, `delete_*`, `get_logs`, `search_openapi`, and `pangolin_api_request`.
  - `trail-hub`: project memory MCP server (workspace `pfsense-pangolin` on `https://trail.aldervall.se`).
- **Topology & CLI helpers**:
  - `docs/topology.md`: authoritative WireGuard mesh, split-horizon DNS, Tailscale, and Pangolin org/site map.
  - `bin/net-audit [--json]`: read-only cross-site auditor for gateways, WG MTU/keepalives/endpoints, DNS parity, outbound NAT, and Pangolin orgs.
  - `bin/pangolin METHOD /path [json]`: lightweight curl wrapper against `PANGOLIN_API_URL` (e.g. `bin/pangolin GET /orgs`).
  - `pangolin/traefik-config.sh`: safe POSIX sh editor for Pangolin's Traefik `dynamic_config.yml` (`enable-api`, `remove-stepca`, supports `--dry-run` + auto-rollback).
  - `./setup.sh` / `./start.sh`: validate keys/reachability, generate local Antigravity plugin configs, and launch Claude Code with `.env` loaded.
- **Skills** (under `.claude/skills/`): `pangolin`, `site-to-site`, and `pfsense-ops`. Load the matching skill before making infrastructure changes.

## Rules

- **Never commit or print secrets**: `.env` and `.agents/plugins/*/mcp_config.json` are git-ignored; never paste keys into chat or commit them.
- **Inspect read-only before mutating**: list/get existing pfSense or Pangolin state before creating, updating, or deleting entries.
- **Pangolin HTTP verb convention**: `PUT` creates resources/targets/rules/sites/redirects, `POST` updates them, `DELETE` deletes them. Use `search_openapi` first if unsure of a path or required body fields.
- **pfSense changes**: back up, change, verify (see `AGENTS.md`). Keep `pangolin-api.aldervall.se` → `10.10.1.3` local DNS overrides intact so LAN/WireGuard traffic matches Traefik's `lan-only` allowlist.
