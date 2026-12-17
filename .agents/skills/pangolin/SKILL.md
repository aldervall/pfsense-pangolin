---
name: pangolin
description: Manage Pangolin reverse proxy, zero-trust resources, sites, targets, rules, domains, logs, and Traefik dynamic config via the Pangolin Integration API MCP server and CLI tools.
---

# Pangolin Integration API & Proxy Management

Use this skill whenever inspecting or changing Pangolin organizations, sites, public/private resources, backend targets, access rules, redirects, clients, logs, or Pangolin's Traefik dynamic config (`10.10.1.3`).

## Endpoints & Authentication

- **Base URL**: `https://pangolin-api.aldervall.se/v1` (Integration API on container port `3003`, routed by Traefik behind the `lan-only` allowlist `10.10.0.0/16` + `100.64.0.0/10`).
- **Do NOT use** `https://pangolin.aldervall.se/api/v1` with API keys — that is the internal web-UI API (session cookies) and rejects API keys with `401`.
- **Local DNS requirement**: `pangolin-api.aldervall.se` must resolve locally to `10.10.1.3` on pfSense (`rng`, `lfg`, `bro`) so LAN/WireGuard requests arrive from `10.10.x.x` rather than WAN IPs.
- **Secrets**: `PANGOLIN_API_URL` and `PANGOLIN_API_KEY` live in `.env` (git-ignored). Never print, log, or commit keys.

## Live Org & Site Map

- **Primary org**: `aldervall`
  - **Local site**: `#45 Aldervall` (`type: local` on `10.10.1.3` — use for LFG `10.10.1.x` services or direct WG targets; never route `10.10.1.x` via a remote Newt site like `sal-rng-prx`).
  - **Online Newt sites**: `#34 sal-rng-prx` (`10.10.0.x`), `#49 sal-lfg-prx` (`10.10.1.x`), `#37 vas-bro-prx` (`10.10.2.x`), `#38 hal-saq-prx`, `#60 sal-trg-prx`, `#64 skognet`.
- **Other orgs**: `bingeit-vip` (`#63 watch.bingeit.vip`), `skogai`, `skogai2`, `test`.
- **Domains**: `aldervall` (`aldervall.se`), `skogix` (`skogai.se`), `bingeit` (`bingeit.vip`), `smallhours` + `yzavw803ts8mf8o` (`smallhours.se` — live `smallhours.se`/`dev.smallhours.se` use `yzavw803ts8mf8o`, do not delete it).

## Available Tools

- **MCP server** (`pangolin` in Claude Code / `pangolin_api` in Antigravity, backed by `pangolin/mcp_server.py`):
  - **Audit & discovery**: `audit_org` (single-call health, hairpin, empty-resource, and health-check audit), `list_orgs`, `get_org`, `list_sites`, `get_site`, `list_domains`, `list_public_resources`, `get_public_resource`, `list_resource_targets`, `list_resource_rules`, `list_private_resources`, `list_redirects`, `list_clients`, `list_users`, `list_roles`, `list_api_keys`, `list_resource_policies`, `get_logs`, `search_openapi`.
  - **Write**: `create_public_resource`, `update_public_resource`, `delete_public_resource`, `create_resource_target`, `update_resource_target`, `delete_resource_target`, `create_resource_rule`, `delete_resource_rule`, `create_private_resource`, `delete_private_resource`, `create_redirect`, `delete_redirect`.
  - **Escape hatch**: `pangolin_api_request(method, path, query?, body?)` for any `/v1` endpoint not covered by a dedicated tool.
- **CLI helpers**: `bin/pangolin METHOD /path [json]`, `bin/net-audit [--json]`, and `pangolin/traefik-config.sh` (`enable-api`, `remove-stepca`, `--dry-run`, 10s log check + auto-rollback).

## Pangolin API Conventions & Pitfalls

- **Verbs are reversed from typical REST**:
  - `PUT` **creates** (`PUT /org/{orgId}/public-resource`, `PUT /public-resource/{resourceId}/target`, `PUT /public-resource/{resourceId}/rule`, `PUT /org/{orgId}/redirect`).
  - `POST` **updates** (`POST /public-resource/{resourceId}`, `POST /target/{targetId}`).
  - `DELETE` **deletes** (note redirect deletion is plural: `DELETE /org/{orgId}/redirects/{redirectId}`).
- **AI Inference Gateway (`mode: "inference"`)**: Resources like `ai.aldervall.se`, `portal.aldervall.se`, `portal.skogai.se`, and `twogpus.aldervall.se` legitimately have `targets: []` — do NOT treat them as broken.
- **Health checks (`hcEnabled`)**: Only enable `hcEnabled: true` after verifying the exact `hcPath` and HTTP status code (`hcStatus`) on the backend (an unverified path returning 302/401/404 will mark a healthy app down).
- **Unknown endpoints**: Run `search_openapi(query=..., tag=..., method=...)` against `/v1/openapi.json` before guessing a path or payload.

## Safe Workflow

1. **Read first**: Run `audit_org(orgId="aldervall")` or `./bin/net-audit` to inspect sites, targets, and existing IDs before changing anything.
2. **Confirm destructive changes**: Double-check `resourceId`/`targetId` and avoid deleting active public resources, targets, or Traefik routes without explicit confirmation.
3. **Verify after edits**: Re-read the resource/target/rule, test the public HTTPS endpoint, or query `get_logs` (`logType: "action"` or `"request"`).
