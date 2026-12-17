# pfsense-pangolin

Workspace for managing the homelab network with **Claude Code** or **Antigravity**: four pfSense firewalls (via MCP) and the Pangolin reverse proxy (via its Integration API MCP server and CLI tools).

| Site | Firewall | LAN | MCP |
|---|---|---|---|
| Ringatan (rng) | pfs.rng.aldervall.se | 10.10.0.0/24 | `pfsense-rng` → 10.10.0.21:3101 |
| Leafgrove (lfg) | pfs.lfg.aldervall.se | 10.10.1.0/24 | `pfsense-lfg` → 10.10.0.21:3102 |
| BRON (bro) | pfs.bro.aldervall.se | 10.10.2.0/24 | `pfsense-bro` → 10.10.0.21:3103 |
| SHQ (shq) | pfs.shq.aldervall.se | 10.10.20.0/24 | `pfsense-shq` → 10.10.0.21:3104 |

Pangolin runs on 10.10.1.3 (`pangolin.aldervall.se`, Integration API at `https://pangolin-api.aldervall.se/v1`).

## Set up a new computer

1. Clone this repo.
2. Run `./setup.sh`. The first run creates `.env` from `.env.example`.
3. Fill in `.env` (it stays on this computer and is git-ignored):
   - `PFSENSE_MCP_*_KEY`: the bearer keys of the MCP containers on 10.10.0.21 (`FW1/2/3/4_MCP_API_KEY` in `/opt/pfsense-mcp-server/.env`).
   - `PANGOLIN_API_KEY`: create a new key per computer in Pangolin, so each one can be revoked on its own.
   - `TRAIL_HUB_TOKEN`: your Trail Hub token for the `pfsense-pangolin` workspace (`https://trail.aldervall.se`).
4. Run `./setup.sh` again until everything says `ok`. This also generates the git-ignored Antigravity MCP configs under `.agents/plugins/*/mcp_config.json` (`pfsense`, `pangolin`, and `trail-hub`).
5. Start your agent in this folder:
   - **Claude Code**: `./start.sh` (loads `.env` so `.mcp.json` can expand `${VARS}`).
   - **Antigravity**: `agy` (discovers `.agents/plugins/{pfsense,pangolin,trail-hub}` and `.agents/skills/{pangolin,site-to-site,pfsense-ops}/`).

The computer needs to reach 10.10.0.x: be on a site LAN, or use Tailscale/Headscale.

## Tools & Skills

- `docs/topology.md`: live WireGuard mesh, split-horizon DNS, Tailscale, and Pangolin org/site reference.
- `bin/net-audit [--json]`: read-only cross-site auditor for pfSense gateways, WireGuard MTU/keepalives/endpoints, DNS parity, NAT symmetry, and Pangolin health.
- `pangolin/mcp_server.py`: zero-dependency Python 3 stdio MCP server for the Pangolin Integration API (`pangolin` in `.mcp.json`, `pangolin_api` in Antigravity), including `audit_org`.
- `bin/pangolin METHOD /path [json]`: small Pangolin Integration API client (`bin/pangolin GET /orgs`).
- `pangolin/traefik-config.sh`: safe Traefik `dynamic_config.yml` editor (`enable-api`, `remove-stepca`, `--dry-run`).
- `.mcp.json`: Claude Code MCP servers, with secrets only as `${VARS}` from `.env`.
- `.claude/skills/` & `.agents/skills/`: `pangolin`, `site-to-site`, and `pfsense-ops` operational skills for Claude Code and Antigravity.
- `CLAUDE.md` & `AGENTS.md`: workspace instructions auto-loaded by Claude Code and Antigravity.
- `.env` and `.agents/plugins/*/mcp_config.json`: local/secret files, git-ignored on every machine.

## Rules

- Never commit `.env`, `.agents/plugins/*/mcp_config.json`, or paste keys into chat.
- pfSense changes: back up, change, verify. See `AGENTS.md`.
