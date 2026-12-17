---
name: site-to-site
description: Optimize and troubleshoot the RNG <-> LFG <-> BRO WireGuard site-to-site mesh, MTU/MSS, symmetric No-NAT, split-horizon DNS, and Tailscale coexistence.
---

# Site-to-Site WireGuard & Routing Optimization

Use this skill when diagnosing latency, packet loss, MTU issues, asymmetric routing, NAT problems, or split-horizon DNS across Ringatan (`rng`), Leafgrove (`lfg`), and BRON (`bro`).

## Baseline Audit First

Run the read-only auditor before making any changes:
```bash
./bin/net-audit
```
And read [docs/topology.md](../../../docs/topology.md) for the live interface/tunnel/subnet matrix.

## Non-Negotiable Invariants

1. **WG endpoints must resolve via public DNS — NEVER locally overridden:**
   - WG peers must point at public A records (`rng.aldervall.se`, `lfg.aldervall.se`, `brn.aldervall.se`, `shq.aldervall.se`), each an explicit DNS-only Cloudflare A record — a missing record silently falls through to the `*.aldervall.se` wildcard (LFG).
   - Never add a local DNS host override for a hostname used by a WG peer on that firewall (causes instant tunnel deadlock on reboot/reload).
   - GUI names (`pfs.{rng,lfg,bro}.aldervall.se`) are for local WebGUI access over WG.
2. **Tailscale `accept-dns=false` on all pfSense hosts:**
   - Tailscale/Headscale must NEVER take over `/etc/resolv.conf` on pfSense. Verify with `tailscale debug prefs | grep CorpDNS`.
   - Keep `hs.aldervall.se` resolving publicly on `rng` and `bro` so Tailscale stays alive as an out-of-band path if WireGuard goes down.
3. **Symmetric No-NAT across site-to-site WG:**
   - All 6 WG links keep `nonat: true` outbound NAT mappings at the top of the hybrid table so remote firewalls see real LAN source IPs (`10.10.{0,1,2}.0/24` + `10.10.99.0/24` toward `rng`).
   - Otherwise, pfSense NATs all traffic to the single tunnel IP (`10.6.21x.x`), and `sshguard` blocking one host blocks the entire remote site.
4. **Uniform MTU & Keepalive:**
   - Keep WireGuard tunnel MTU consistent with its assigned pfSense interface (`1440`) and set `persistentkeepalive: 25` on all site-to-site peers.

## Safe Change Order (Remote-Site Safety)

1. Verify public DNS of the target endpoint before editing any WG peer (`dig +short @1.1.1.1 <host> A`).
2. Edit **one firewall at a time**, always verifying `get_gateway_status` returns `online` and `0%` loss before moving to the next firewall.
3. If deleting multiple NAT mappings by ID, delete in **descending `mapping_id` order** with `apply_immediately: false`, then call `apply_nat_changes` once (pfSense RESTAPI shifts indices immediately on delete).
4. Remember pfSense RESTAPI's display quirk: a WAN outbound NAT rule with blank target (`interface address`) renders as `target: "lan:ip"` in RESTAPI — verify with `get_pf_rules` (`/tmp/rules.debug`) before touching it.
