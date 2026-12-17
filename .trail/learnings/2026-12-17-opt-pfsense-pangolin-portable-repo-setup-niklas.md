---
title: "Repo keeps secrets out of git and talks to Pangolin only through its Integration API"
author: Niklas
date: 2026-12-17
id: l-4e4451d1
scope: repo
status: active
touches:
  - start.sh
  - setup.sh
---

## Decided
- The repo is portable across computers (GitHub `aldervall/pfsense-pangolin`, branch main). Secrets live only in `.env` (chmod 600, git-ignored); `.mcp.json` uses `${VAR}` expansion, so Claude must be started with `./start.sh`, which loads `.env`.
- `./setup.sh` checks that every key is set and every endpoint answers; an MCP server answering 406 means reachable with an accepted key.
- Pangolin API keys only work on the Integration API (`https://pangolin-api.aldervall.se/v1`, behind Traefik's lan-only allowlist 10.10.0.0/16 + 100.64.0.0/10), not on the web UI's `/api/v1`, which uses session cookies and answers 401 to keys.

## Watch out
- `pangolin-api.aldervall.se` must resolve to 10.10.1.3 locally on each firewall, or requests arrive from the WAN and fail the allowlist.
- A Pangolin API key was once pasted into a chat: rotate it. As of 2026-12-17 the key in `.env` gets 403 from the Integration API (`setup.sh`, `bin/net-audit`).
- MCP entries in a computer's local scope (`~/.claude.json`) override the project `.mcp.json` entries of the same name; remove stale local ones if a server behaves differently than `.mcp.json` says.

In the code:
- `start.sh` loads `.env`, then launches Claude; `setup.sh` validates and writes the Antigravity plugin configs
- `.env.example` lists every variable (PANGOLIN_API_URL/KEY, PFSENSE_MCP_{RNG,LFG,BRO,SHQ}_{URL,KEY}, TRAIL_HUB_URL/TOKEN)

Related: pfsense-mcp-server-setup, homelab-site-naming
