---
title: "pfSense LANs reach Tailscale-only networks through outbound NAT to the firewall's tailnet IP"
author: Niklas
date: 2026-12-17
branch: main
cost: { minutes: 194, tokens: 691305 }
id: l-4e00c40e
scope: repo
status: active
src: agent
touches:
  - docs/topology.md
  - ".gemini/settings.json"
  - AGENTS.md
  - GEMINI.md
  - opencode.json
  - ".agents/skills/site-to-site/SKILL.md"
  - ".env.example"
  - CLAUDE.md
  - README.md
  - bin/net-audit
---

## Decided
- LAN traffic from a pfSense site into Tailscale (e.g. ZCOPE 192.168.1.0/24 via subnet router zcp-prx) goes out with the firewall's own tailnet IP as source: `tailscale0` is assigned as an OPT interface with no IP config, plus a hybrid outbound NAT rule LAN → destination → the firewall's 100.64.x address. Done on RNG (opt5, 100.64.0.27) and LFG (opt9, 100.64.0.13).
- newt stays at ZCOPE for publishing services through Pangolin; the newt static routes are the fallback path.

## Tried and ruled out
- Routing LAN-sourced traffic (10.10.x) into Tailscale without NAT: the remote side answers, but replies never reach the pfSense pf state (stays 0:0). Headscale ACL with CIDR sources was added but did not fix it on its own.

## Watch out
- Removing a static route that Tailscale also wants does not make Tailscale install its route: toggle `tailscale set --accept-routes=false` / `true` afterwards.
- Tailscale learns peers' LAN endpoints through other overlays (newt). After removing such a path, give it ~10–60 s to renegotiate before testing.
- LFG has older outbound NAT rules "RINGGATAN" on the `Tailscale` group; they pointed at 100.64.0.56 (a dead address) and silently broke LAN → tailnet traffic until fixed to 100.64.0.13 on 2026-12-17. New NAT rules must not be shadowed by them.
- LFG cannot reach its own DERP relay (hs.aldervall.se resolves to its own WAN), so it relays via Helsinki.
- In ad-hoc PHP on pfSense, `filter_configure_sync()` dies with "undefined function filter_generate_dummynet_rules" unless shaper.inc is loaded; the config is already written. Use `/etc/rc.filter_configure_sync` instead; the error shows up as a pfSense "crash report" (/tmp/PHP_errors.log).
- On RT-AC53 at ZCOPE, a DHCP change triggered a ~30 min outage: don't change it remotely.

In the code: docs/topology.md (ZCOPE_LAN paragraph).
