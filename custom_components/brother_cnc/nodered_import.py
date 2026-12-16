"""Pull READ node IDs out of a Node-RED flows.json (for the custom-node picker).

Takes every OpcUa-Item, and node IDs written in function/inject/change nodes,
but skips anything that feeds an OpcUa-Client set to write or method, and
anything on a known Brother write path (mode, panel keys, program select,
start/stop, tool-editor writes). Only read nodes come out.
"""

from __future__ import annotations

import json
import re

from .presets import is_write_path

NODEID_RE = re.compile(r"ns=\d+;(?:s=[^\"'\n,;\]\)`]+|i=\d+|g=[0-9a-fA-F-]{36}|b=[A-Za-z0-9+/=]+)")
READ_ACTIONS = {"read", "subscribe", "monitor", "readmultiple", "browse", "info", "events"}


def _clean(nodeid: str) -> str:
    return nodeid.strip().rstrip("\\")


def _client_actions(start: dict, by_id: dict[str, dict], hops: int = 4) -> set[str]:
    """Actions of the OpcUa-Client nodes this node feeds (a few hops down)."""
    actions: set[str] = set()
    frontier, seen = [start], set()
    for _ in range(hops):
        nxt = []
        for node in frontier:
            for port in node.get("wires") or []:
                for target_id in port or []:
                    if target_id in seen:
                        continue
                    seen.add(target_id)
                    target = by_id.get(target_id)
                    if not target:
                        continue
                    if str(target.get("type", "")).lower() == "opcua-client":
                        actions.add(str(target.get("action", "")).lower())
                    else:
                        nxt.append(target)
        frontier = nxt
    return actions


def _is_write_feed(node: dict, by_id: dict[str, dict]) -> bool:
    actions = _client_actions(node, by_id)
    return bool(actions) and not (actions & READ_ACTIONS)


def parse_flows(text: str) -> list[dict]:
    """Return [{"nodeid", "name", "path", "datatype"}] for READ nodes in a flows.json."""
    try:
        data = json.loads(text)
    except (ValueError, TypeError) as err:
        raise ValueError(f"Not valid JSON: {err}") from err
    if isinstance(data, dict):
        data = data.get("flows", [data])
    if not isinstance(data, list):
        raise ValueError("flows.json should be a list of nodes")

    by_id = {n.get("id"): n for n in data if isinstance(n, dict)}
    tabs = {n.get("id"): n.get("label", "") for n in data
            if isinstance(n, dict) and n.get("type") == "tab"}
    found: dict[str, dict] = {}
    blocked: set[str] = set()

    def add(nodeid: str, name: str, path: str, datatype: str = "") -> None:
        nodeid = _clean(nodeid)
        if not NODEID_RE.fullmatch(nodeid) or is_write_path(nodeid):
            return
        entry = found.get(nodeid)
        if entry is None or (name and not entry["name"]):
            found[nodeid] = {"nodeid": nodeid, "name": (name or "").strip(), "path": path,
                             "datatype": datatype or (entry or {}).get("datatype", "")}

    for node in data:
        if not isinstance(node, dict):
            continue
        ntype = str(node.get("type", "")).lower()
        tab = tabs.get(node.get("z"), "")
        nname = (node.get("name", "") or "").strip()
        writes = _is_write_feed(node, by_id)
        if ntype == "opcua-item":
            item = _clean(str(node.get("item", "")))
            if writes:
                blocked.add(item)
            else:
                add(item, nname, f"{tab}/{nname}".strip("/"), str(node.get("datatype", "")))
            continue
        if ntype not in {"function", "inject", "change"}:
            continue
        blob = json.dumps(node).replace('\\"', '"')
        for match in NODEID_RE.finditer(blob):
            nid = _clean(match.group(0))
            if writes or _near_method(blob, match.start()):
                blocked.add(nid)
                continue
            add(nid, _label_near(blob, match.start()) or nname, f"{tab}/{nname}".strip("/"))
    for nid in blocked:
        found.pop(nid, None)
    return sorted(found.values(), key=lambda c: c["nodeid"])


def _near_method(blob: str, pos: int) -> bool:
    before = blob[max(0, pos - 30):pos].lower()
    return "methodid" in before or "objectid" in before


def _label_near(blob: str, pos: int) -> str:
    """Guess a label written just before a node ID in code, like `spindleLoad: "ns=..."`."""
    before = blob[max(0, pos - 80):pos]
    m = re.search(r"([A-Za-z_][A-Za-z0-9_ ]{2,40})[\"']?\s*[:=,]\s*[\\\"']*\s*$", before)
    if m:
        word = m.group(1).strip()
        if word.lower() not in {"topic", "item", "nodeid", "payload", "msg", "var", "let", "const"}:
            return word
    return ""
