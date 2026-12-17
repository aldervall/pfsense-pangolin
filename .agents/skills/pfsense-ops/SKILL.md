---
name: pfsense-ops
description: Safe pfSense CE 2.9.2 operations across RNG, LFG, and BRO via MCP (backup-change-verify, RESTAPI 2.11 quirks, Login Protection, Kea DHCP, and pf verification).
---

# pfSense Operations Runbook (`rng`, `lfg`, `bro`)

Use this skill for firewall rules, NAT, DNS Resolver (Unbound), Kea DHCP, certificates, or system diagnostics across the three pfSense CE 2.9.2 nodes (`pfsense-rng`, `pfsense-lfg`, `pfsense-bro`).

## Standard Workflow

1. **Inspect read-only first**: `system_status`, `get_gateway_status`, `search_firewall_rules`, `search_nat_outbound_mappings`, `search_dns_host_overrides`.
2. **Verify compiled enforcement** with `get_pf_rules` (`/tmp/rules.debug`) when NAT or firewall rules look unexpected in the REST API.
3. **Batch & apply safely**: Set `apply_immediately: false` for multi-item edits, delete list items in **descending `id` order**, then call the matching `apply_*_changes` tool once.
4. **Verify after applying**: Re-run `get_gateway_status`, `diagnose_dns_resolution`, or `run_ping_diagnostic`, and run `./bin/net-audit` for cross-site checks.

## Known pfSense CE 2.9.2 & RESTAPI 2.11 Quirks

- **Blank `source_port` / `target` in legacy XML**:
  - `update_nat_outbound_mapping` PATCH can reject legacy rules whose `source_port` is `""` with HTTP 400 `FIELD_EMPTY_NOT_ALLOWED`.
  - Blank interface-address NAT targets display as `"lan:ip"` in RESTAPI responses even when compiled pf uses the real interface IP; always confirm with `get_pf_rules` before modifying.
- **Hybrid outbound NAT ordering**: New manual rules append to the bottom; `nonat: true` rules must sit at the top to take precedence over automatic/NAT rules.
- **WebGUI cert changes**: REST PATCH `/system/webgui/settings` can silently fail or complain about blank port; use PHP (`config_set_path('system/webgui/ssl-certref', ...)` + `write_config` + `/etc/rc.restart_webgui`) if needed.
- **Login Protection (sshguard)**: Keep `10.10.0.21` and site LAN/WG subnets in Login Protection pass lists so automated MCP/SSH checks never lock out a site.
- **Kea DHCP**: Default `decline-probation-period` is 86400s (set `3600` in custom Kea config); both `dhcp4.leases` and `dhcp4.leases.2` are read on startup; `config-reload` does not re-read lease files.
- **Hung command guard**: Never run `pfctl -a miniupnpd -sn` on RNG (hangs).
