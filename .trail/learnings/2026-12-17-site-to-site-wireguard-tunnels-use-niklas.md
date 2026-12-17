---
title: "Site-to-site WireGuard tunnels use public site names, one port per link, and never Tailscale DNS"
author: Niklas
date: 2026-12-17
branch: main
cost: { minutes: 1, tokens: 0 }
id: l-271b04ed
scope: repo
status: active
src: agent
touches:
  - docs/topology.md
  - bin/net-audit
  - ".mcp.json"
  - setup.sh
---

## Decided
- WG peer endpoints are always the explicit public `<site>.aldervall.se` records (rng, lfg, bro, shq), each its own DNS-only Cloudflare A record. `pfs.<site>` names are only for the webGUI and get local split-horizon overrides, so they must never be a WG endpoint on a firewall that overrides them (tunnel deadlock).
- One UDP port per link, identical on both ends; a new link takes the next free port.
- New site SHQ is a spoke linked to RNG only (the user did not want LFG/BRO links), so it is left out of the cross-site DNS parity check.

## Tried and ruled out
- One port for all tunnels on a firewall: impossible with one tunnel interface per site (each needs its own UDP socket); merging peers into one interface would lose per-site gateways and rules.
- Plain static route on SHQ alone: Tailscale (acceptroutes on) already held 10.10.0.0/24, and the WG route only took over after re-running pfSense routing setup.

## Watch out
- A missing Cloudflare record does not fail: it falls through to the `*.aldervall.se` wildcard, which is LFG's WAN. BRO's "rng.aldervall.se" pointed at LFG for months and only worked because RNG's keepalives made WireGuard roam to the right address.
- Tailscale with accept-dns on rewrites the firewall's resolv.conf; Headscale then answered pfs.rng with 10.10.0.1 and the WG tunnel silently ran inside Tailscale. Keep acceptdns off on every pfSense.
- After a Cloudflare change, flush the firewall's unbound cache for that name before re-applying WireGuard, or it keeps the old answer for up to 5 minutes.
- After a WG restart, dpinger reports the WG gateways "down" for about a minute (60 s averaging); that is normal.
- The MCP containers on 10.10.0.21 reach LFG/BRO/SHQ only through the tunnels. The workstation reaches the firewalls over Tailscale subnet routes, so do risky tunnel changes over SSH, not via MCP.

In the code:
- `docs/topology.md`: port scheme and endpoint naming notes, SHQ rows
- `bin/net-audit`: SITE_META["shq"] with `dns_parity: False`, EXPECTED_PUBLIC_DNS
- Ports: RNG-LFG 51820, RNG-BRO 51821, LFG-BRO 51822, RNG-SHQ 51823; SHQ transit 10.6.213.0/30
- Unbound flush: `unbound-control -c /var/unbound/unbound.conf flush <name>`
- Tailscale DNS check: `tailscale debug prefs | grep CorpDNS` must be false
