#!/usr/bin/env bash
# Check that this computer is ready: .env present, keys filled in, endpoints reachable.
cd "$(dirname "$0")"
umask 077 # files with keys must be private from the moment they are created
ok=1
if [ ! -f .env ]; then cp .env.example .env; chmod 600 .env; echo "Created .env from .env.example: fill in the keys, then run me again."; exit 1; fi
[ "$(stat -c %a .env 2>/dev/null || stat -f %Lp .env)" = 600 ] || { chmod 600 .env; echo "fixed .env permissions to 600"; }
set -a; . ./.env; set +a
for v in PANGOLIN_API_URL PANGOLIN_API_KEY PFSENSE_MCP_RNG_KEY PFSENSE_MCP_LFG_KEY PFSENSE_MCP_BRO_KEY TRAIL_HUB_TOKEN; do
  [ -n "${!v:-}" ] && echo "ok    $v is set" || { echo "MISSING $v"; ok=0; }
done
if [ -n "${PFSENSE_MCP_RNG_KEY:-}" ] && [ -n "${PFSENSE_MCP_LFG_KEY:-}" ] && [ -n "${PFSENSE_MCP_BRO_KEY:-}" ]; then
  mkdir -p .agents/plugins/pfsense
  python3 - <<'PY'
import json, os

cfg = {
    "mcpServers": {
        "rng": {
            "url": os.environ.get("PFSENSE_MCP_RNG_URL") or "http://10.10.0.21:3101/mcp",
            "headers": {"Authorization": f"Bearer {os.environ['PFSENSE_MCP_RNG_KEY']}"},
        },
        "lfg": {
            "url": os.environ.get("PFSENSE_MCP_LFG_URL") or "http://10.10.0.21:3102/mcp",
            "headers": {"Authorization": f"Bearer {os.environ['PFSENSE_MCP_LFG_KEY']}"},
        },
        "bro": {
            "url": os.environ.get("PFSENSE_MCP_BRO_URL") or "http://10.10.0.21:3103/mcp",
            "headers": {"Authorization": f"Bearer {os.environ['PFSENSE_MCP_BRO_KEY']}"},
        },
    }
}
if os.environ.get("PFSENSE_MCP_SHQ_KEY"):
    cfg["mcpServers"]["shq"] = {
        "url": os.environ.get("PFSENSE_MCP_SHQ_URL") or "http://10.10.0.21:3104/mcp",
        "headers": {"Authorization": f"Bearer {os.environ['PFSENSE_MCP_SHQ_KEY']}"},
    }
out = ".agents/plugins/pfsense/mcp_config.json"
with open(out, "w") as f:
    json.dump(cfg, f, indent=2)
    f.write("\n")
os.chmod(out, 0o600)
PY
  [ $? = 0 ] && echo "ok    wrote .agents/plugins/pfsense/mcp_config.json" || { echo "FAIL  could not write .agents/plugins/pfsense/mcp_config.json"; ok=0; }
fi
mkdir -p .agents/plugins/pangolin
python3 - <<'PY'
import json, os

cfg = {
    "mcpServers": {
        "api": {
            "command": "python3",
            "args": [os.path.abspath("pangolin/mcp_server.py")],
        }
    }
}
out = ".agents/plugins/pangolin/mcp_config.json"
with open(out, "w") as f:
    json.dump(cfg, f, indent=2)
    f.write("\n")
os.chmod(out, 0o600)
PY
[ $? = 0 ] && echo "ok    wrote .agents/plugins/pangolin/mcp_config.json" || { echo "FAIL  could not write .agents/plugins/pangolin/mcp_config.json"; ok=0; }
if [ -n "${TRAIL_HUB_TOKEN:-}" ]; then
  mkdir -p .agents/plugins/trail-hub
  python3 - <<'PY'
import json, os

cfg = {
    "mcpServers": {
        "pfsense-pangolin": {
            "url": os.environ.get("TRAIL_HUB_URL") or "https://trail.aldervall.se/mcp?workspace=pfsense-pangolin",
            "headers": {"Authorization": f"Bearer {os.environ['TRAIL_HUB_TOKEN']}"},
        }
    }
}
out = ".agents/plugins/trail-hub/mcp_config.json"
with open(out, "w") as f:
    json.dump(cfg, f, indent=2)
    f.write("\n")
os.chmod(out, 0o600)
PY
  [ $? = 0 ] && echo "ok    wrote .agents/plugins/trail-hub/mcp_config.json" || { echo "FAIL  could not write .agents/plugins/trail-hub/mcp_config.json"; ok=0; }
fi
check() { # name url [bearer]
  code=$(curl -s -m 8 -o /dev/null -w '%{http_code}' ${3:+-H "Authorization: Bearer $3"} "$2")
  case "$code" in
    000|'') echo "FAIL  $1 unreachable ($2)"; ok=0;;
    401|403) echo "FAIL  $1 reachable but key rejected ($code)"; ok=0;;
    404) echo "FAIL  $1 not found, check the URL ($code)"; ok=0;;
    5*) echo "FAIL  $1 server error ($code)"; ok=0;;
    *) echo "ok    $1 reachable ($code)";;
  esac
}
check pfsense-rng "${PFSENSE_MCP_RNG_URL:-http://10.10.0.21:3101/mcp}" "$PFSENSE_MCP_RNG_KEY"
check pfsense-lfg "${PFSENSE_MCP_LFG_URL:-http://10.10.0.21:3102/mcp}" "$PFSENSE_MCP_LFG_KEY"
check pfsense-bro "${PFSENSE_MCP_BRO_URL:-http://10.10.0.21:3103/mcp}" "$PFSENSE_MCP_BRO_KEY"
if [ -n "${PFSENSE_MCP_SHQ_KEY:-}" ]; then
  check pfsense-shq "${PFSENSE_MCP_SHQ_URL:-http://10.10.0.21:3104/mcp}" "$PFSENSE_MCP_SHQ_KEY"
else
  echo "skip  pfsense-shq (optional, PFSENSE_MCP_SHQ_KEY not set)"
fi
check pangolin-api "$PANGOLIN_API_URL/orgs" "$PANGOLIN_API_KEY"
check trail-hub "${TRAIL_HUB_URL:-https://trail.aldervall.se/mcp?workspace=pfsense-pangolin}" "$TRAIL_HUB_TOKEN"
command -v python3 >/dev/null && echo "ok    python3 installed" || { echo "FAIL  python3 not installed"; ok=0; }
if command -v claude >/dev/null || command -v agy >/dev/null; then
  echo "ok    agent CLI found ($(command -v claude >/dev/null && echo -n 'claude '; command -v agy >/dev/null && echo -n 'agy'))"
else
  echo "FAIL  neither claude nor agy CLI installed"
  ok=0
fi
[ $ok = 1 ] && echo "All good. Start Claude with ./start.sh or Antigravity with agy." || { echo "Fix the items above (MCP hosts need LAN, WireGuard or Tailscale access to 10.10.0.x)."; exit 1; }
