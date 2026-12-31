#!/usr/bin/env python3
"""Zero-dependency stdio MCP server for the Pangolin Integration API (/v1).

Reads PANGOLIN_API_URL and PANGOLIN_API_KEY from environment variables, falling
back to <repo>/.env. Speaks MCP JSON-RPC 2.0 over newline-delimited stdio.
Never prints, logs, or returns secret values.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

SERVER_INFO = {"name": "pangolin-api", "version": "1.0.0"}
# Newest first. Handshake versions use initialize; modern ones declare the version in _meta.
MODERN_PROTOCOL_VERSIONS = ["2026-07-28"]
HANDSHAKE_PROTOCOL_VERSIONS = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"]
SUPPORTED_PROTOCOL_VERSIONS = MODERN_PROTOCOL_VERSIONS + HANDSHAKE_PROTOCOL_VERSIONS
PROTOCOL_VERSION_META = "io.modelcontextprotocol/protocolVersion"
CAPABILITIES = {"tools": {"listChanged": False}}
# Extra result fields for modern requests; the tool list is static, so it can be cached.
MODERN_RESULT = {
    "resultType": "complete",
    "_meta": {"io.modelcontextprotocol/serverInfo": SERVER_INFO},
}
CACHE_HINTS = {"ttlMs": 3600000, "cacheScope": "public"}
REPO_ROOT = Path(__file__).resolve().parent.parent
ALLOWED_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}
LOG_TYPES = ["request", "action", "access", "connection", "dns", "ssh", "analytics"]

_OPENAPI_CACHE: dict[str, Any] | None = None


def _load_dotenv(path: Path) -> dict[str, str]:
    vals: dict[str, str] = {}
    if not path.is_file():
        return vals
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip()
        if len(v) >= 2 and ((v[0] == v[-1] == '"') or (v[0] == v[-1] == "'")):
            v = v[1:-1]
        if k:
            vals[k] = v
    return vals


def _get_config() -> tuple[str, str]:
    dotenv = _load_dotenv(REPO_ROOT / ".env")
    url = os.environ.get("PANGOLIN_API_URL") or dotenv.get("PANGOLIN_API_URL") or ""
    key = os.environ.get("PANGOLIN_API_KEY") or dotenv.get("PANGOLIN_API_KEY") or ""
    url = url.strip().rstrip("/")
    key = key.strip()
    if not url or not key:
        raise RuntimeError(
            "PANGOLIN_API_URL and PANGOLIN_API_KEY must be set in the environment or .env"
        )
    return url, key


def _api_request(
    method: str,
    path: str,
    query: dict[str, Any] | None = None,
    body: Any = None,
) -> Any:
    base_url, api_key = _get_config()
    m = method.upper().strip()
    if m not in ALLOWED_METHODS:
        raise ValueError(f"Unsupported HTTP method: {method}")
    if not isinstance(path, str) or not path.startswith("/"):
        raise ValueError("path must start with '/'")

    url = f"{base_url}{path}"
    if query:
        filtered = {
            str(k): str(v).lower() if isinstance(v, bool) else str(v)
            for k, v in query.items()
            if v is not None
        }
        if filtered:
            sep = "&" if "?" in url else "?"
            url = f"{url}{sep}{urllib.parse.urlencode(filtered)}"

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
        "User-Agent": "pfsense-pangolin-mcp/1.0",
    }
    data_bytes: bytes | None = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data_bytes = json.dumps(body).encode("utf-8")

    req = urllib.request.Request(url, data=data_bytes, headers=headers, method=m)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            if not raw:
                return {"status": resp.status, "ok": True}
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                return {"status": resp.status, "text": raw}
    except urllib.error.HTTPError as exc:
        err_raw = exc.read().decode("utf-8", errors="replace")
        try:
            err_body: Any = json.loads(err_raw) if err_raw else None
        except json.JSONDecodeError:
            err_body = err_raw
        raise RuntimeError(
            json.dumps({"httpStatus": exc.code, "reason": exc.reason, "error": err_body}, ensure_ascii=False)
        ) from None
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error contacting Pangolin API: {exc.reason}") from None


def _get_openapi() -> dict[str, Any]:
    global _OPENAPI_CACHE
    if _OPENAPI_CACHE is None:
        spec = _api_request("GET", "/openapi.json")
        if not isinstance(spec, dict) or "paths" not in spec:
            raise RuntimeError("Unexpected response from /openapi.json")
        _OPENAPI_CACHE = spec
    return _OPENAPI_CACHE


def _search_openapi(
    query: str | None = None,
    tag: str | None = None,
    method: str | None = None,
) -> dict[str, Any]:
    spec = _get_openapi()
    q_low = query.lower().strip() if query else ""
    t_low = tag.lower().strip() if tag else ""
    m_up = method.upper().strip() if method else ""
    matches: list[dict[str, Any]] = []

    for path, methods in spec.get("paths", {}).items():
        if not isinstance(methods, dict):
            continue
        for m, op in methods.items():
            mu = m.upper()
            if mu not in ALLOWED_METHODS or not isinstance(op, dict):
                continue
            if m_up and mu != m_up:
                continue
            tags = op.get("tags") or []
            if t_low and not any(t_low in str(tg).lower() for tg in tags):
                continue
            summary = str(op.get("summary") or op.get("description") or "")
            if q_low and q_low not in path.lower() and q_low not in summary.lower() and not any(
                q_low in str(tg).lower() for tg in tags
            ):
                continue

            req_params = [
                f"{p.get('name')} ({p.get('in')})"
                for p in op.get("parameters", [])
                if isinstance(p, dict) and p.get("required")
            ]
            rb_schema = (
                op.get("requestBody", {})
                .get("content", {})
                .get("application/json", {})
                .get("schema", {})
            )
            req_body = rb_schema.get("required") if isinstance(rb_schema, dict) else None
            matches.append(
                {
                    "method": mu,
                    "path": path,
                    "tags": tags,
                    "requiredParams": req_params,
                    "requiredBodyFields": req_body or [],
                    "summary": summary[:160],
                }
            )
            if len(matches) >= 50:
                return {"truncated": True, "count": len(matches), "endpoints": matches}

    return {"truncated": False, "count": len(matches), "endpoints": matches}


def _enc(val: Any) -> str:
    return urllib.parse.quote(str(val), safe="")


def _audit_org(org_id: str) -> dict[str, Any]:
    """Audit sites, domains, resources, targets, hairpins, and health checks for one org."""
    oid = _enc(org_id)
    sites = (
        _api_request("GET", f"/org/{oid}/sites", query={"pageSize": 200})
        .get("data", {})
        .get("sites", [])
    )
    domains = _api_request("GET", f"/org/{oid}/domains").get("data", {}).get("domains", [])
    pubs = (
        _api_request("GET", f"/org/{oid}/public-resources", query={"pageSize": 200})
        .get("data", {})
        .get("resources", [])
    )
    privs = (
        _api_request("GET", f"/org/{oid}/private-resources", query={"pageSize": 200})
        .get("data", {})
        .get("resources", [])
    )
    redirs = _api_request("GET", f"/org/{oid}/redirects").get("data", {}).get("redirects", [])

    site_by_id = {s.get("siteId"): s for s in sites}
    offline_sites = [
        {"siteId": s.get("siteId"), "name": s.get("name"), "newtVersion": s.get("newtVersion")}
        for s in sites
        if s.get("type") == "newt" and s.get("online") is False
    ]
    newt_versions = sorted(
        {str(s.get("newtVersion")) for s in sites if s.get("type") == "newt" and s.get("online") and s.get("newtVersion")}
    )

    domain_counts: dict[str, list[str]] = {}
    for d in domains:
        bd = str(d.get("baseDomain") or "")
        domain_counts.setdefault(bd, []).append(str(d.get("domainId")))
    duplicate_domains = {k: v for k, v in domain_counts.items() if len(v) > 1}

    zero_target_enabled: list[dict[str, Any]] = []
    hairpins: list[dict[str, Any]] = []
    duplicate_targets: list[dict[str, Any]] = []
    total_enabled_targets = 0
    hc_enabled_targets = 0
    resources_summary: list[dict[str, Any]] = []

    for r in pubs:
        rid = r.get("resourceId")
        host = r.get("fullDomain") or r.get("name")
        mode = r.get("mode")
        enabled = bool(r.get("enabled"))
        targs = _api_request("GET", f"/public-resource/{_enc(rid)}/targets").get("data", {}).get("targets", [])

        enabled_targs = [t for t in targs if t.get("enabled")]
        if enabled and mode != "inference" and len(enabled_targs) == 0:
            zero_target_enabled.append({"resourceId": rid, "host": host, "mode": mode})

        seen_keys: dict[tuple[Any, Any, Any, Any], int] = {}
        for t in targs:
            tid = t.get("targetId")
            sid = t.get("siteId")
            ip = str(t.get("ip") or "")
            port = t.get("port")
            method = t.get("method")
            key = (ip, port, method, t.get("path"))
            if key in seen_keys:
                duplicate_targets.append(
                    {"resourceId": rid, "host": host, "targetId": tid, "duplicateOf": seen_keys[key], "ip": ip, "port": port}
                )
            else:
                seen_keys[key] = tid

            if t.get("enabled"):
                total_enabled_targets += 1
                if t.get("hcEnabled"):
                    hc_enabled_targets += 1

            site = site_by_id.get(sid, {})
            sname = str(site.get("name") or "")
            stype = str(site.get("type") or "")
            # Detect obvious cross-site hairpins for known site LANs
            if stype != "local":
                if ip.startswith("10.10.1.") and "lfg" not in sname.lower():
                    hairpins.append({"resourceId": rid, "host": host, "targetId": tid, "ip": ip, "siteId": sid, "siteName": sname, "reason": "10.10.1.x target routed via non-LFG site"})
                elif ip.startswith("10.10.0.") and "rng" not in sname.lower() and stype == "newt" and "watch." not in sname.lower():
                    hairpins.append({"resourceId": rid, "host": host, "targetId": tid, "ip": ip, "siteId": sid, "siteName": sname, "reason": "10.10.0.x target routed via non-RNG Newt site"})
                elif ip.startswith("10.10.2.") and "bro" not in sname.lower():
                    hairpins.append({"resourceId": rid, "host": host, "targetId": tid, "ip": ip, "siteId": sid, "siteName": sname, "reason": "10.10.2.x target routed via non-BRO site"})

        resources_summary.append(
            {
                "resourceId": rid,
                "host": host,
                "enabled": enabled,
                "mode": mode,
                "sso": r.get("sso"),
                "targetCount": len(targs),
            }
        )

    return {
        "orgId": org_id,
        "counts": {
            "sites": len(sites),
            "domains": len(domains),
            "publicResources": len(pubs),
            "privateResources": len(privs),
            "redirects": len(redirs),
            "enabledTargets": total_enabled_targets,
            "healthCheckedTargets": hc_enabled_targets,
        },
        "offlineNewtSites": offline_sites,
        "onlineNewtVersions": newt_versions,
        "duplicateDomains": duplicate_domains,
        "zeroTargetEnabledResources": zero_target_enabled,
        "crossSiteHairpins": hairpins,
        "duplicateTargets": duplicate_targets,
        "sites": [
            {
                "siteId": s.get("siteId"),
                "name": s.get("name"),
                "type": s.get("type"),
                "online": s.get("online"),
                "newtVersion": s.get("newtVersion"),
            }
            for s in sites
        ],
        "publicResources": resources_summary,
    }


def _obj_schema(
    properties: dict[str, Any],
    required: list[str] | None = None,
    additional: bool = False,
) -> dict[str, Any]:
    schema: dict[str, Any] = {
        "type": "object",
        "properties": properties,
        "additionalProperties": additional,
    }
    if required:
        schema["required"] = required
    return schema


TOOLS: list[dict[str, Any]] = [
    {
        "name": "list_orgs",
        "description": "List all Pangolin organizations accessible with the configured API key.",
        "inputSchema": _obj_schema({}),
    },
    {
        "name": "get_org",
        "description": "Get details for a single Pangolin organization.",
        "inputSchema": _obj_schema({"orgId": {"type": "string", "description": "Organization ID"}}, ["orgId"]),
    },
    {
        "name": "list_sites",
        "description": "List all sites (Newt/WireGuard connectors) in an organization.",
        "inputSchema": _obj_schema({"orgId": {"type": "string", "description": "Organization ID"}}, ["orgId"]),
    },
    {
        "name": "get_site",
        "description": "Get details for a single site by numeric siteId.",
        "inputSchema": _obj_schema({"siteId": {"type": "integer", "description": "Numeric site ID"}}, ["siteId"]),
    },
    {
        "name": "list_domains",
        "description": "List configured domains in an organization.",
        "inputSchema": _obj_schema({"orgId": {"type": "string", "description": "Organization ID"}}, ["orgId"]),
    },
    {
        "name": "list_public_resources",
        "description": "List public proxy resources in an organization with optional filters.",
        "inputSchema": _obj_schema(
            {
                "orgId": {"type": "string", "description": "Organization ID"},
                "query": {"type": "string", "description": "Search filter"},
                "enabled": {"type": "boolean", "description": "Filter by enabled state"},
                "protocol": {"type": "string", "description": "Filter by protocol (e.g., tcp, udp, http)"},
                "siteId": {"type": "integer", "description": "Filter by siteId"},
                "page": {"type": "integer", "description": "Page number (1-based)"},
                "pageSize": {"type": "integer", "description": "Items per page"},
            },
            ["orgId"],
        ),
    },
    {
        "name": "get_public_resource",
        "description": "Get details for a single public resource by resourceId.",
        "inputSchema": _obj_schema({"resourceId": {"type": "integer", "description": "Public resource ID"}}, ["resourceId"]),
    },
    {
        "name": "list_resource_targets",
        "description": "List backend targets attached to a public resource.",
        "inputSchema": _obj_schema({"resourceId": {"type": "integer", "description": "Public resource ID"}}, ["resourceId"]),
    },
    {
        "name": "list_resource_rules",
        "description": "List access/path rules configured on a public resource.",
        "inputSchema": _obj_schema({"resourceId": {"type": "integer", "description": "Public resource ID"}}, ["resourceId"]),
    },
    {
        "name": "list_private_resources",
        "description": "List private (zero-trust tunnel) resources in an organization.",
        "inputSchema": _obj_schema({"orgId": {"type": "string", "description": "Organization ID"}}, ["orgId"]),
    },
    {
        "name": "list_redirects",
        "description": "List HTTP redirects in an organization.",
        "inputSchema": _obj_schema({"orgId": {"type": "string", "description": "Organization ID"}}, ["orgId"]),
    },
    {
        "name": "list_clients",
        "description": "List VPN/device clients in an organization.",
        "inputSchema": _obj_schema({"orgId": {"type": "string", "description": "Organization ID"}}, ["orgId"]),
    },
    {
        "name": "list_users",
        "description": "List users in an organization.",
        "inputSchema": _obj_schema({"orgId": {"type": "string", "description": "Organization ID"}}, ["orgId"]),
    },
    {
        "name": "list_roles",
        "description": "List roles in an organization.",
        "inputSchema": _obj_schema({"orgId": {"type": "string", "description": "Organization ID"}}, ["orgId"]),
    },
    {
        "name": "list_api_keys",
        "description": "List Integration API keys (metadata only, never secrets) in an organization.",
        "inputSchema": _obj_schema({"orgId": {"type": "string", "description": "Organization ID"}}, ["orgId"]),
    },
    {
        "name": "list_resource_policies",
        "description": "List reusable public resource policies in an organization.",
        "inputSchema": _obj_schema({"orgId": {"type": "string", "description": "Organization ID"}}, ["orgId"]),
    },
    {
        "name": "get_logs",
        "description": "Query organization logs (request, action, access, connection, dns, ssh, or analytics).",
        "inputSchema": _obj_schema(
            {
                "orgId": {"type": "string", "description": "Organization ID"},
                "logType": {"type": "string", "enum": LOG_TYPES, "description": "Log stream type"},
                "limit": {"type": "integer", "description": "Max records to return"},
                "offset": {"type": "integer", "description": "Pagination offset"},
                "host": {"type": "string", "description": "Filter by host"},
                "ip": {"type": "string", "description": "Filter by IP address"},
                "resourceId": {"type": "integer", "description": "Filter by resourceId"},
                "timeStart": {"type": "string", "description": "ISO-8601 start timestamp"},
                "timeEnd": {"type": "string", "description": "ISO-8601 end timestamp"},
            },
            ["orgId", "logType"],
        ),
    },
    {
        "name": "search_openapi",
        "description": "Search Pangolin Integration API endpoints from /v1/openapi.json (cached in memory, max 50 results).",
        "inputSchema": _obj_schema(
            {
                "query": {"type": "string", "description": "Substring to match in path, summary, or tags"},
                "tag": {"type": "string", "description": "OpenAPI tag filter (e.g., Public Resource, Site, Domain)"},
                "method": {"type": "string", "enum": sorted(ALLOWED_METHODS), "description": "HTTP method filter"},
            }
        ),
    },
    {
        "name": "audit_org",
        "description": "Single-call read-only audit of a Pangolin organization (sites, Newt versions, empty resources, cross-site hairpins, duplicate targets, and health-check coverage).",
        "inputSchema": _obj_schema({"orgId": {"type": "string", "description": "Organization ID"}}, ["orgId"]),
    },
    {
        "name": "create_public_resource",
        "description": "Create a public resource (PUT /org/{orgId}/public-resource). HTTP requires name+domainId; raw TCP/UDP requires name+proxyPort.",
        "inputSchema": _obj_schema(
            {
                "orgId": {"type": "string", "description": "Organization ID"},
                "body": {"type": "object", "description": "Request JSON body (e.g., name, domainId, subdomain, http, protocol)"},
            },
            ["orgId", "body"],
        ),
    },
    {
        "name": "update_public_resource",
        "description": "Update an existing public resource (POST /public-resource/{resourceId}).",
        "inputSchema": _obj_schema(
            {
                "resourceId": {"type": "integer", "description": "Public resource ID"},
                "body": {"type": "object", "description": "Fields to update on the public resource"},
            },
            ["resourceId", "body"],
        ),
    },
    {
        "name": "delete_public_resource",
        "description": "Delete a public resource (DELETE /public-resource/{resourceId}).",
        "inputSchema": _obj_schema({"resourceId": {"type": "integer", "description": "Public resource ID"}}, ["resourceId"]),
    },
    {
        "name": "create_resource_target",
        "description": "Add a backend target to a public resource (PUT /public-resource/{resourceId}/target).",
        "inputSchema": _obj_schema(
            {
                "resourceId": {"type": "integer", "description": "Public resource ID"},
                "siteId": {"type": "integer", "description": "Site ID hosting the target"},
                "ip": {"type": "string", "description": "Target IP or hostname reachable from the site"},
                "port": {"type": "integer", "description": "Target port"},
                "method": {"type": "string", "description": "Target scheme/method (e.g., http, https, h2c)"},
                "enabled": {"type": "boolean", "description": "Whether the target is enabled"},
                "path": {"type": "string", "description": "Optional path match"},
                "pathMatchType": {"type": "string", "description": "Optional path match type (e.g., prefix, exact, regex)"},
                "priority": {"type": "integer", "description": "Target priority"},
                "extra": {"type": "object", "description": "Additional target fields (health check, rewritePath, etc.)"},
            },
            ["resourceId", "siteId", "ip", "port"],
        ),
    },
    {
        "name": "update_resource_target",
        "description": "Update an existing target (POST /target/{targetId}).",
        "inputSchema": _obj_schema(
            {
                "targetId": {"type": "integer", "description": "Target ID"},
                "siteId": {"type": "integer", "description": "Site ID"},
                "ip": {"type": "string", "description": "Target IP or hostname"},
                "port": {"type": "integer", "description": "Target port"},
                "method": {"type": "string", "description": "Target scheme/method"},
                "enabled": {"type": "boolean", "description": "Whether the target is enabled"},
                "extra": {"type": "object", "description": "Additional target fields"},
            },
            ["targetId", "siteId", "ip"],
        ),
    },
    {
        "name": "delete_resource_target",
        "description": "Delete a target (DELETE /target/{targetId}).",
        "inputSchema": _obj_schema({"targetId": {"type": "integer", "description": "Target ID"}}, ["targetId"]),
    },
    {
        "name": "create_resource_rule",
        "description": "Add a rule to a public resource (PUT /public-resource/{resourceId}/rule).",
        "inputSchema": _obj_schema(
            {
                "resourceId": {"type": "integer", "description": "Public resource ID"},
                "action": {"type": "string", "description": "Rule action (e.g., ACCEPT, DENY)"},
                "match": {"type": "string", "description": "Match field (e.g., IP, CIDR, COUNTRY, PATH)"},
                "value": {"type": "string", "description": "Match value"},
                "priority": {"type": "integer", "description": "Rule evaluation priority"},
                "enabled": {"type": "boolean", "description": "Whether the rule is enabled"},
            },
            ["resourceId", "action", "match", "value", "priority"],
        ),
    },
    {
        "name": "delete_resource_rule",
        "description": "Delete a rule from a public resource (DELETE /public-resource/{resourceId}/rule/{ruleId}).",
        "inputSchema": _obj_schema(
            {
                "resourceId": {"type": "integer", "description": "Public resource ID"},
                "ruleId": {"type": "integer", "description": "Rule ID"},
            },
            ["resourceId", "ruleId"],
        ),
    },
    {
        "name": "create_private_resource",
        "description": "Create a private resource (PUT /org/{orgId}/private-resource). Requires name, mode, userIds, roleIds, clientIds in body.",
        "inputSchema": _obj_schema(
            {
                "orgId": {"type": "string", "description": "Organization ID"},
                "body": {"type": "object", "description": "Private resource payload"},
            },
            ["orgId", "body"],
        ),
    },
    {
        "name": "delete_private_resource",
        "description": "Delete a private resource (DELETE /private-resource/{resourceId}).",
        "inputSchema": _obj_schema({"resourceId": {"type": "integer", "description": "Private resource ID"}}, ["resourceId"]),
    },
    {
        "name": "create_redirect",
        "description": "Create an HTTP redirect (PUT /org/{orgId}/redirect). Requires name and destinationHost in body.",
        "inputSchema": _obj_schema(
            {
                "orgId": {"type": "string", "description": "Organization ID"},
                "body": {"type": "object", "description": "Redirect payload"},
            },
            ["orgId", "body"],
        ),
    },
    {
        "name": "delete_redirect",
        "description": "Delete an HTTP redirect (DELETE /org/{orgId}/redirects/{redirectId}).",
        "inputSchema": _obj_schema(
            {
                "orgId": {"type": "string", "description": "Organization ID"},
                "redirectId": {"type": "integer", "description": "Redirect ID"},
            },
            ["orgId", "redirectId"],
        ),
    },
    {
        "name": "pangolin_api_request",
        "description": "Call any Pangolin Integration API /v1 endpoint directly. Use search_openapi first to verify path and fields.",
        "inputSchema": _obj_schema(
            {
                "method": {"type": "string", "enum": sorted(ALLOWED_METHODS), "description": "HTTP method"},
                "path": {"type": "string", "description": "Endpoint path under /v1, starting with '/' (e.g., /orgs)"},
                "query": {"type": "object", "description": "Optional query parameters"},
                "body": {"type": "object", "description": "Optional JSON request body"},
            },
            ["method", "path"],
        ),
    },
]


def _dispatch_tool(name: str, args: dict[str, Any]) -> Any:
    if name == "list_orgs":
        return _api_request("GET", "/orgs")
    if name == "get_org":
        return _api_request("GET", f"/org/{_enc(args['orgId'])}")
    if name == "list_sites":
        return _api_request("GET", f"/org/{_enc(args['orgId'])}/sites")
    if name == "get_site":
        return _api_request("GET", f"/site/{_enc(args['siteId'])}")
    if name == "list_domains":
        return _api_request("GET", f"/org/{_enc(args['orgId'])}/domains")
    if name == "list_public_resources":
        q = {k: args.get(k) for k in ("query", "enabled", "protocol", "siteId", "page", "pageSize")}
        return _api_request("GET", f"/org/{_enc(args['orgId'])}/public-resources", query=q)
    if name == "get_public_resource":
        return _api_request("GET", f"/public-resource/{_enc(args['resourceId'])}")
    if name == "list_resource_targets":
        return _api_request("GET", f"/public-resource/{_enc(args['resourceId'])}/targets")
    if name == "list_resource_rules":
        return _api_request("GET", f"/public-resource/{_enc(args['resourceId'])}/rules")
    if name == "list_private_resources":
        return _api_request("GET", f"/org/{_enc(args['orgId'])}/private-resources")
    if name == "list_redirects":
        return _api_request("GET", f"/org/{_enc(args['orgId'])}/redirects")
    if name == "list_clients":
        return _api_request("GET", f"/org/{_enc(args['orgId'])}/clients")
    if name == "list_users":
        return _api_request("GET", f"/org/{_enc(args['orgId'])}/users")
    if name == "list_roles":
        return _api_request("GET", f"/org/{_enc(args['orgId'])}/roles")
    if name == "list_api_keys":
        return _api_request("GET", f"/org/{_enc(args['orgId'])}/api-keys")
    if name == "list_resource_policies":
        return _api_request("GET", f"/org/{_enc(args['orgId'])}/resource-policies")
    if name == "get_logs":
        lt = str(args["logType"])
        if lt not in LOG_TYPES:
            raise ValueError(f"Unsupported logType: {lt}")
        q = {k: args.get(k) for k in ("limit", "offset", "host", "ip", "resourceId", "timeStart", "timeEnd")}
        return _api_request("GET", f"/org/{_enc(args['orgId'])}/logs/{lt}", query=q)
    if name == "search_openapi":
        return _search_openapi(args.get("query"), args.get("tag"), args.get("method"))
    if name == "audit_org":
        return _audit_org(str(args["orgId"]))
    if name == "create_public_resource":
        return _api_request("PUT", f"/org/{_enc(args['orgId'])}/public-resource", body=args["body"])
    if name == "update_public_resource":
        return _api_request("POST", f"/public-resource/{_enc(args['resourceId'])}", body=args["body"])
    if name == "delete_public_resource":
        return _api_request("DELETE", f"/public-resource/{_enc(args['resourceId'])}")
    if name == "create_resource_target":
        payload: dict[str, Any] = dict(args.get("extra") or {})
        for k in ("siteId", "ip", "port", "method", "enabled", "path", "pathMatchType", "priority"):
            if k in args and args[k] is not None:
                payload[k] = args[k]
        return _api_request("PUT", f"/public-resource/{_enc(args['resourceId'])}/target", body=payload)
    if name == "update_resource_target":
        payload = dict(args.get("extra") or {})
        for k in ("siteId", "ip", "port", "method", "enabled"):
            if k in args and args[k] is not None:
                payload[k] = args[k]
        return _api_request("POST", f"/target/{_enc(args['targetId'])}", body=payload)
    if name == "delete_resource_target":
        return _api_request("DELETE", f"/target/{_enc(args['targetId'])}")
    if name == "create_resource_rule":
        payload = {
            k: args[k]
            for k in ("action", "match", "value", "priority", "enabled")
            if k in args and args[k] is not None
        }
        return _api_request("PUT", f"/public-resource/{_enc(args['resourceId'])}/rule", body=payload)
    if name == "delete_resource_rule":
        return _api_request(
            "DELETE",
            f"/public-resource/{_enc(args['resourceId'])}/rule/{_enc(args['ruleId'])}",
        )
    if name == "create_private_resource":
        return _api_request("PUT", f"/org/{_enc(args['orgId'])}/private-resource", body=args["body"])
    if name == "delete_private_resource":
        return _api_request("DELETE", f"/private-resource/{_enc(args['resourceId'])}")
    if name == "create_redirect":
        return _api_request("PUT", f"/org/{_enc(args['orgId'])}/redirect", body=args["body"])
    if name == "delete_redirect":
        return _api_request(
            "DELETE",
            f"/org/{_enc(args['orgId'])}/redirects/{_enc(args['redirectId'])}",
        )
    if name == "pangolin_api_request":
        return _api_request(
            args["method"],
            args["path"],
            query=args.get("query"),
            body=args.get("body"),
        )
    raise KeyError(f"Unknown tool: {name}")


def _write_msg(msg: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _error_response(req_id: Any, code: int, message: str, data: Any = None) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    return {"jsonrpc": "2.0", "id": req_id, "error": error}


def main() -> int:
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        req_id: Any = None
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            _write_msg(_error_response(None, -32700, f"Parse error: {exc}"))
            continue

        if not isinstance(req, dict):
            _write_msg(_error_response(None, -32600, "Invalid Request"))
            continue

        req_id = req.get("id")
        method = req.get("method")
        params = req.get("params") or {}

        # Notifications have no id and expect no response.
        if req_id is None:
            continue

        try:
            if method == "initialize":
                proto = params.get("protocolVersion") if isinstance(params, dict) else None
                if proto not in HANDSHAKE_PROTOCOL_VERSIONS:
                    proto = HANDSHAKE_PROTOCOL_VERSIONS[0]
                result = {
                    "protocolVersion": proto,
                    "capabilities": CAPABILITIES,
                    "serverInfo": SERVER_INFO,
                }
                _write_msg({"jsonrpc": "2.0", "id": req_id, "result": result})
                continue

            meta = params.get("_meta") if isinstance(params, dict) else None
            version = meta.get(PROTOCOL_VERSION_META) if isinstance(meta, dict) else None
            if version is not None and version not in SUPPORTED_PROTOCOL_VERSIONS:
                _write_msg(
                    _error_response(
                        req_id,
                        -32022,
                        "Unsupported protocol version",
                        {"supported": SUPPORTED_PROTOCOL_VERSIONS, "requested": version},
                    )
                )
                continue
            modern = version in MODERN_PROTOCOL_VERSIONS
            extra = MODERN_RESULT if modern else {}

            if method == "server/discover":
                result = {
                    "supportedVersions": SUPPORTED_PROTOCOL_VERSIONS,
                    "capabilities": CAPABILITIES,
                    **MODERN_RESULT,
                    **CACHE_HINTS,
                }
                _write_msg({"jsonrpc": "2.0", "id": req_id, "result": result})
            elif method == "ping" and not modern:
                _write_msg({"jsonrpc": "2.0", "id": req_id, "result": {}})
            elif method == "tools/list":
                result = {"tools": TOOLS, **extra}
                if modern:
                    result.update(CACHE_HINTS)
                _write_msg({"jsonrpc": "2.0", "id": req_id, "result": result})
            elif method == "tools/call":
                tool_name = params.get("name")
                tool_args = params.get("arguments") or {}
                if not isinstance(tool_name, str) or not isinstance(tool_args, dict):
                    _write_msg(_error_response(req_id, -32602, "Invalid params"))
                    continue
                try:
                    data = _dispatch_tool(tool_name, tool_args)
                    text = json.dumps(data, indent=2, ensure_ascii=False)
                    _write_msg(
                        {
                            "jsonrpc": "2.0",
                            "id": req_id,
                            "result": {
                                "content": [{"type": "text", "text": text}],
                                "isError": False,
                                **extra,
                            },
                        }
                    )
                except KeyError as exc:
                    _write_msg(_error_response(req_id, -32602, str(exc)))
                except Exception as exc:
                    _write_msg(
                        {
                            "jsonrpc": "2.0",
                            "id": req_id,
                            "result": {
                                "content": [{"type": "text", "text": str(exc)}],
                                "isError": True,
                                **extra,
                            },
                        }
                    )
            else:
                _write_msg(_error_response(req_id, -32601, f"Method not found: {method}"))
        except Exception as exc:
            print(f"Unhandled MCP error: {exc}", file=sys.stderr)
            _write_msg(_error_response(req_id, -32603, f"Internal error: {exc}"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
