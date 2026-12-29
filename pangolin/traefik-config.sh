#!/bin/sh
# Edit Pangolin's Traefik dynamic config safely (POSIX sh + awk, works on Alpine/busybox).
#
#   traefik-config.sh enable-api     [--dry-run] [--host NAME]
#       Adds router "int-api-router": https://<host> -> integration-service (pangolin:3003),
#       protected by the existing "lan-only" allowlist. Default host: pangolin-api.aldervall.se
#       Also removes the old commented-out int-api-router block.
#
#   traefik-config.sh remove-stepca  [--dry-run]
#       Removes everything that only served the old step-ca:
#         http.serversTransports.stepca-transport
#         http.routers  stepca-router, pfsense-rng-acme, pfsense-rng, pfsense-lfg (mTLS via step-ca)
#         http.services stepca-service, pfsense-rng-acme-svc, pfsense-rng-svc, pfsense-lfg-svc
#         tcp.routers.stepca-passthrough, tcp.services.stepca-tcp
#         tls.options.stepca-mtls
#       Keeps pfsense-transport and the pfsense-brg/hal/zcp services.
#
# Every real run: backup (dynamic_config.yml.bak-<time>), YAML check if python3+yaml exist,
# then watches the Traefik log for 10 s and restores the backup automatically on errors.
#
# Env: CONFIG=path to dynamic_config.yml (default: ./traefik/dynamic_config.yml, run from pangolin/config)
#      TRAEFIK_CONTAINER=traefik
set -eu

CONFIG="${CONFIG:-./traefik/dynamic_config.yml}"
TRAEFIK_CONTAINER="${TRAEFIK_CONTAINER:-traefik}"
API_HOST="pangolin-api.aldervall.se"
DRY=0
CMD="${1:-}"; [ $# -gt 0 ] && shift
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) DRY=1 ;;
    --host) shift; API_HOST="${1:?--host needs a name}" ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

usage() { sed -n '2,22p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
[ -n "$CMD" ] || usage
[ -f "$CONFIG" ] || { echo "Config not found: $CONFIG (set CONFIG=... or cd to pangolin/config)" >&2; exit 1; }

TMP="$(mktemp)"; TMP2="$(mktemp)"
trap 'rm -f "$TMP" "$TMP2"' EXIT

# Remove whole YAML mapping blocks by dotted path (2-space style indentation, as Pangolin uses).
# Also drops the old commented int-api-router block and the misleading
# "# --- Integration API (subdomain) ---" comment that sat above stepca-router.
remove_paths() { # $1 = space separated dotted paths, $2 = 1 to also drop old comment blocks
  awk -v paths="$1" -v dropcomments="$2" '
    function indent(s) { match(s, /^ */); return RLENGTH }
    BEGIN { n = split(paths, p, " "); for (i = 1; i <= n; i++) del[p[i]] = 1; deleting = 0; depth = 0; lastblank = 0 }
    {
      line = $0
      blank = (line ~ /^[ \t]*$/)
      if (dropcomments == "1") {
        if (incomm) { if (line ~ /^#/) next; incomm = 0 }
        if (line ~ /^#[ ]+int-api-router:/) { incomm = 1; next }
        if (line ~ /^[ ]*# --- Integration API \(subdomain\) ---[ ]*$/) next
      }
      if (deleting) {
        if (blank) next
        comment = (line ~ /^[ ]*#/)
        if (indent(line) > delind) { if (!comment) held = ""; next }
        # A comment further left may still be inside the block: hold it until the next real line.
        if (comment) { held = held line "\n"; next }
        deleting = 0
        printf "%s", held; held = ""
      }
      if (!blank && line !~ /^[ ]*#/ && match(line, /^ *[A-Za-z0-9_.-]+:/)) {
        ind = indent(line)
        key = substr(line, ind + 1); sub(/:.*/, "", key)
        while (depth > 0 && stackind[depth] >= ind) depth--
        path = (depth > 0 ? stackpath[depth] "." : "") key
        depth++; stackind[depth] = ind; stackpath[depth] = path
        if (path in del) { deleting = 1; delind = ind; depth--; next }
      }
      if (blank) { if (lastblank) next; lastblank = 1; print ""; next }
      lastblank = 0
      print line
    }
    END { printf "%s", held }' "$CONFIG"
}

# Remove the given section keys if they were left with no children (e.g. "routers:" after
# its only router was removed). Only the listed paths are touched, nothing else.
prune_empty() { # $1 = file, $2 = space separated dotted paths that may be pruned
  awk -v paths="$2" '
    function indent(s) { match(s, /^ */); return RLENGTH }
    BEGIN { n = split(paths, p, " "); for (i = 1; i <= n; i++) ok[p[i]] = 1 }
    { l[NR] = $0 }
    END {
      depth = 0
      for (i = 1; i <= NR; i++) {
        s = l[i]
        if (s !~ /^[ \t]*$/ && s !~ /^[ ]*#/ && match(s, /^ *[A-Za-z0-9_.-]+:/)) {
          ind = indent(s); key = substr(s, ind + 1); sub(/:.*/, "", key)
          while (depth > 0 && stackind[depth] >= ind) depth--
          path = (depth > 0 ? stackpath[depth] "." : "") key
          depth++; stackind[depth] = ind; stackpath[depth] = path
          if ((path in ok) && s ~ /:[ \t]*$/) {
            j = i + 1
            while (j <= NR && (l[j] ~ /^[ \t]*$/ || l[j] ~ /^[ ]*#/)) j++
            if (j > NR || indent(l[j]) <= ind) { depth--; continue }
          }
        }
        print s
      }
    }' "$1"
}

add_api_router() { # file in -> stdout
  awk -v host="$API_HOST" '
    { print }
    !done && /^http:/ { inhttp = 1 }
    !done && inhttp && /^  routers:[ \t]*$/ {
      print "    # --- Pangolin Integration API (API keys), LAN + Tailscale only ---"
      print "    int-api-router:"
      print "      rule: \"Host(`" host "`)\""
      print "      service: integration-service"
      print "      entryPoints:"
      print "        - websecure"
      print "      middlewares:"
      print "        - lan-only"
      print "      tls:"
      print "        certResolver: letsencrypt"
      print ""
      done = 1
    }
    END { if (!done) exit 3 }' "$1"
}

case "$CMD" in
  enable-api)
    if grep -q '^    int-api-router:' "$CONFIG"; then echo "int-api-router already exists, nothing to do."; exit 0; fi
    grep -q '^    integration-service:' "$CONFIG" || { echo "integration-service (pangolin:3003) not found under http.services" >&2; exit 1; }
    grep -q '^    lan-only:' "$CONFIG" || { echo "lan-only middleware not found under http.middlewares" >&2; exit 1; }
    remove_paths "" 1 > "$TMP2"
    add_api_router "$TMP2" > "$TMP" || { echo "could not find http.routers section" >&2; exit 1; }
    ;;
  remove-stepca)
    remove_paths "http.serversTransports.stepca-transport http.routers.stepca-router http.routers.pfsense-rng-acme http.routers.pfsense-rng http.routers.pfsense-lfg http.services.stepca-service http.services.pfsense-rng-acme-svc http.services.pfsense-rng-svc http.services.pfsense-lfg-svc tcp.routers.stepca-passthrough tcp.services.stepca-tcp tls.options.stepca-mtls" 1 > "$TMP2"
    PRUNE="http.serversTransports tcp.routers tcp.services tcp tls.options tls"
    prune_empty "$TMP2" "$PRUNE" > "$TMP"; prune_empty "$TMP" "$PRUNE" > "$TMP2"; cp "$TMP2" "$TMP"
    if grep -n -i 'stepca' "$TMP" >/dev/null; then echo "warning: 'stepca' still mentioned at:"; grep -n -i 'stepca' "$TMP"; fi
    ;;
  *) usage ;;
esac

if cmp -s "$CONFIG" "$TMP"; then echo "No changes needed."; exit 0; fi
echo "=== changes to $CONFIG ==="
diff -u "$CONFIG" "$TMP" || true
[ "$DRY" = 1 ] && { echo "=== dry run: nothing written ==="; exit 0; }

if command -v python3 >/dev/null 2>&1 && python3 -c 'import yaml' 2>/dev/null; then
  python3 -c 'import sys,yaml; yaml.safe_load(open(sys.argv[1]))' "$TMP" || { echo "YAML check failed, nothing written." >&2; exit 1; }
  echo "YAML check: ok"
fi

BAK="$CONFIG.bak-$(date +%Y%m%d-%H%M%S)-$$"
cp -p "$CONFIG" "$BAK"
since="$(date -u +%Y-%m-%dT%H:%M:%SZ)"   # before the write, so an immediate Traefik error is not missed
cat "$TMP" > "$CONFIG"   # keep the same inode so Traefik's file watcher (and bind mounts) see it
echo "Written. Backup: $BAK"

if command -v docker >/dev/null 2>&1 && docker inspect "$TRAEFIK_CONTAINER" >/dev/null 2>&1; then
  echo "Watching Traefik log for 10 s..."
  sleep 10
  esc="$(printf '\033')"   # Traefik v3 colours its log: strip the codes, or "ERR " never matches
  errs="$(docker logs --since "$since" "$TRAEFIK_CONTAINER" 2>&1 | sed "s/${esc}\[[0-9;]*m//g" | grep -i -E 'level=error|"level":"error"|ERR ' | grep -i -E 'dynamic_config|yaml|router|service|middleware|tls|unmarshal|provider=file|file provider' || true)"
  if [ -n "$errs" ]; then
    echo "Traefik reported errors after the change:"; echo "$errs"
    cat "$BAK" > "$CONFIG"
    echo "Restored the backup. Nothing changed."
    exit 1
  fi
  echo "No Traefik errors. Done."
else
  echo "Traefik container '$TRAEFIK_CONTAINER' not found: check 'docker compose logs traefik' yourself (set TRAEFIK_CONTAINER=...)."
fi
