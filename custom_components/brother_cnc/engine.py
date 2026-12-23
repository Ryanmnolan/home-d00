"""READ-ONLY OPC UA engine for Brother CNC-D00 machines.

No Home Assistant imports here, so it can be tested on its own.

There is NO write path in this file: the client only connects, browses and
sends Read requests. Nothing calls write_value, call_method or similar.

Polling rules (all built in, none optional):
  1. One connection per machine, and one request in flight at a time
     (asyncio.Lock). Reads never overlap.
  2. Every poll rate is snapped to a shared step (1, 2, 5, 10, 15, 30 s,
     1, 2, 5, 10, 15, 30 min, 1 h). All steps divide one hour, so nodes line
     up on shared seconds.
  3. Every node that is due on a tick is read together in ONE Read request
     (split only above max_batch nodes).
  4. If a read runs long, missed ticks are skipped, not queued. Late nodes
     are read once on the next tick, then go back to their own schedule.
  5. A node that answers with a bad status 3 times in a row is paused and
     retried every 10 minutes, so a wrong node ID can't slow the rest down.
  6. A lost connection stops all polling. Reconnect waits 5, 10, 30, then
     60 s between tries. After reconnecting, everything is read once.
  7. Disabled nodes are never read. Never faster than once per second.
  8. Running / idle rates: each node has a rate for while a program is
     running and a (usually slower) idle rate. When the machine starts
     running, idle-rate nodes are read right away and switch to the fast rate.
  9. Linked nodes are read in the same request (e.g. ATCTLD always comes
     with PDSP), so data that must match is never mixed from two moments.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
import logging
import time
from typing import Any

from asyncua import Client, ua

from .const import BACKOFF_STEPS, BAD_LIMIT, BAD_RETRY, snap_interval

_LOGGER = logging.getLogger(__name__)


class CannotConnect(Exception):
    """Machine did not answer."""


class AuthFailed(Exception):
    """Username/password rejected."""


@dataclass
class NodeState:
    key: str
    nodeid: str
    interval: int
    idle_interval: int = 0
    read_with: tuple[str, ...] = ()
    next_due: int = 0
    value: Any = None
    ok: bool = False
    status: str = "not read yet"
    bad_count: int = 0
    paused: bool = False
    last_read: float | None = None


@dataclass
class Stats:
    connected: bool = False
    polls: int = 0
    nodes_read: int = 0
    last_batch: int = 0
    last_read_ms: float = 0.0
    skipped_ticks: int = 0
    reconnects: int = 0
    callback_errors: int = 0
    last_error: str | None = None
    paused_nodes: list[str] = field(default_factory=list)


def _to_python(value: Any) -> Any:
    """Turn OPC UA variants into plain JSON-friendly values."""
    if isinstance(value, ua.LocalizedText):
        return value.Text
    if isinstance(value, ua.QualifiedName):
        return value.Name
    if isinstance(value, (ua.NodeId,)):
        return value.to_string()
    if isinstance(value, bytes):
        return value.hex()
    if isinstance(value, (list, tuple)):
        return [_to_python(v) for v in value]
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


class BrotherClient:
    """A read-only OPC UA client with one shared lock."""

    def __init__(self, host: str, port: int, username: str | None = None,
                 password: str | None = None, timeout: float = 5.0) -> None:
        self.url = f"opc.tcp://{host}:{port}"
        self._username = username or None
        self._password = password or None
        self._timeout = timeout
        self._client: Client | None = None
        self.lock = asyncio.Lock()

    @property
    def connected(self) -> bool:
        return self._client is not None

    async def connect(self) -> None:
        # Our own reads already prove the link every second, so the library's
        # keep-alive read only runs every 30 s (less traffic, less overlap).
        client = Client(self.url, timeout=self._timeout, watchdog_intervall=30.0)
        client.name = "Home-D00 (reads)"
        client.description = "Home-D00 (reads)"
        if self._username:
            client.set_user(self._username)
            client.set_password(self._password or "")
        try:
            await asyncio.wait_for(client.connect(), self._timeout + 5)
        except ua.UaStatusCodeError as err:
            text = str(err)
            if "Identity" in text or "User" in text or "Access" in text:
                raise AuthFailed(text) from err
            raise CannotConnect(text) from err
        except (OSError, asyncio.TimeoutError, ConnectionError) as err:
            raise CannotConnect(str(err) or type(err).__name__) from err
        except asyncio.CancelledError:
            raise
        except Exception as err:  # noqa: BLE001 - any other failure must keep retrying
            try:
                await client.disconnect()
            except Exception:  # noqa: BLE001
                pass
            raise CannotConnect(f"{type(err).__name__}: {err}") from err
        self._client = client

    async def disconnect(self) -> None:
        client, self._client = self._client, None
        if client is not None:
            try:
                await asyncio.wait_for(client.disconnect(), 3)
            except Exception:  # noqa: BLE001 - already lost; nothing to save
                pass

    async def server_info(self) -> dict[str, Any]:
        """Small read used to test a connection."""
        async with self.lock:
            assert self._client is not None
            ns = await self._client.get_namespace_array()
            return {"namespaces": ns}

    async def read(self, nodeids: list[str]) -> list[tuple[bool, Any, str]]:
        """ONE Read request for all node IDs. Returns (ok, value, status) per node.

        A bad node gives (False, None, status) without failing the others.
        Raises on a lost connection.
        """
        if self._client is None:
            raise ConnectionError("not connected")
        params = ua.ReadParameters()
        parsed: list[ua.NodeId | None] = []
        from .presets import is_write_path
        for nid in nodeids:
            if is_write_path(nid):
                parsed.append(None)
                continue
            try:
                node_id = ua.NodeId.from_string(nid)
            except Exception:  # noqa: BLE001 - user typo in a node ID
                parsed.append(None)
                continue
            parsed.append(node_id)
            rv = ua.ReadValueId()
            rv.NodeId = node_id
            rv.AttributeId = ua.AttributeIds.Value
            params.NodesToRead.append(rv)
        results: list[ua.DataValue] = []
        if params.NodesToRead:
            async with self.lock:
                results = await asyncio.wait_for(
                    self._client.uaclient.read(params), self._timeout + 2)
        out: list[tuple[bool, Any, str]] = []
        it = iter(results)
        for node_id in parsed:
            if node_id is None:
                out.append((False, None, "Invalid node ID"))
                continue
            dv = next(it)
            code = dv.StatusCode
            if code is not None and not code.is_good():
                out.append((False, None, code.name))
            else:
                value = dv.Value.Value if dv.Value is not None else None
                out.append((True, _to_python(value), "Good"))
        return out

    async def browse(self, max_nodes: int = 4000, max_depth: int = 8) -> list[dict]:
        """Walk the address space and list every Variable (read-only browse)."""
        if self._client is None:
            raise ConnectionError("not connected")
        found: list[dict] = []
        seen: set[str] = set()
        start = self._client.nodes.objects
        queue: list[tuple[Any, str, int]] = [(start, "", 0)]
        server_id = ua.NodeId(ua.ObjectIds.Server).to_string()
        while queue and len(seen) < max_nodes:
            node, path, depth = queue.pop(0)
            async with self.lock:
                try:
                    refs = await node.get_children_descriptions()
                except ua.UaError:
                    continue
            for ref in refs:
                nid = ref.NodeId.to_string()
                if nid in seen or nid == server_id:
                    continue
                seen.add(nid)
                name = ref.DisplayName.Text or ref.BrowseName.Name or nid
                child_path = f"{path}/{name}" if path else name
                if ref.NodeClass == ua.NodeClass.Variable:
                    found.append({"nodeid": nid, "name": name, "path": child_path})
                if ref.NodeClass in (ua.NodeClass.Object, ua.NodeClass.Variable) and depth < max_depth:
                    queue.append((self._client.get_node(ref.NodeId), child_path, depth + 1))
        return found


class Poller:
    """Runs the polling rules for one machine."""

    def __init__(self, client: BrotherClient, nodes: dict[str, tuple],
                 on_update: Callable[[set[str], set[str]], None] | None = None,
                 max_batch: int = 100, clock: Callable[[], float] = time.monotonic) -> None:
        self.client = client
        self.max_batch = max(1, int(max_batch))
        self.on_update = on_update or (lambda _changed, _read: None)
        self.running: bool | None = None
        self.stats = Stats()
        self._clock = clock
        self._t0 = clock()
        self._tick = 0
        self._stop = asyncio.Event()
        self._backoff_i = 0
        self._was_connected = False
        # nodes: {key: (nodeid, interval[, idle_interval[, read_with]])}
        self.nodes: dict[str, NodeState] = {}
        for key, spec in nodes.items():
            nid, iv = spec[0], spec[1]
            if not nid or not str(nid).strip():
                continue
            idle = spec[2] if len(spec) > 2 and spec[2] else iv
            with_ = tuple(spec[3]) if len(spec) > 3 and spec[3] else ()
            self.nodes[key] = NodeState(key, str(nid).strip(), snap_interval(iv),
                                        snap_interval(idle), with_)

    # ---- one tick ---------------------------------------------------------
    def effective_interval(self, node: NodeState) -> int:
        """Rule 8: idle rate only when we KNOW no program is running."""
        return node.idle_interval if self.running is False else node.interval

    def set_running(self, running: bool | None, tick: int | None = None) -> None:
        if running == self.running:
            return
        was, self.running = self.running, running
        if running is not False and was is False:
            now = int(self._clock() - self._t0) if tick is None else tick
            for node in self.nodes.values():
                if not node.paused and node.idle_interval != node.interval:
                    node.next_due = min(node.next_due, now)

    def due_keys(self, tick: int) -> list[str]:
        due = [k for k, n in self.nodes.items() if n.next_due <= tick]
        # Rule 9: drag linked nodes into the same request.
        for k in list(due):
            for other in self.nodes[k].read_with:
                if other in self.nodes and other not in due and not self.nodes[other].paused:
                    due.append(other)
        return due

    def _schedule(self, node: NodeState, tick: int) -> None:
        if node.paused:
            node.next_due = tick + BAD_RETRY
        else:
            # Next multiple of the node's own step: keeps nodes aligned.
            iv = self.effective_interval(node)
            node.next_due = (tick // iv + 1) * iv

    def refresh_all(self) -> None:
        """Read every node again on the next tick (after a write)."""
        for node in self.nodes.values():
            node.next_due = 0

    async def poll_once(self, tick: int) -> tuple[set[str], set[str]]:
        """Read everything due at `tick` in as few requests as possible.

        Returns (changed keys, keys read OK in this tick).
        """
        due = self.due_keys(tick)
        changed: set[str] = set()
        read_ok: set[str] = set()
        if not due:
            return changed, read_ok
        started = time.perf_counter()
        for i in range(0, len(due), self.max_batch):
            chunk = due[i:i + self.max_batch]
            results = await self.client.read([self.nodes[k].nodeid for k in chunk])
            now = time.time()
            for key, (ok, value, status) in zip(chunk, results):
                node = self.nodes[key]
                node.last_read = now
                if ok:
                    if node.paused:
                        _LOGGER.info("Node %s (%s) answering again", key, node.nodeid)
                    node.bad_count, node.paused = 0, False
                    read_ok.add(key)
                    if not node.ok or node.value != value:
                        changed.add(key)
                    node.ok, node.value, node.status = True, value, status
                else:
                    node.bad_count += 1
                    if node.ok or node.status != status:
                        changed.add(key)
                    node.ok, node.value, node.status = False, None, status
                    if node.bad_count >= BAD_LIMIT and not node.paused:
                        node.paused = True
                        _LOGGER.warning("Pausing node %s (%s): %s (retry every %s s)",
                                        key, node.nodeid, status, BAD_RETRY)
                self._schedule(node, tick)
        self.stats.polls += 1
        self.stats.nodes_read += len(due)
        self.stats.last_batch = len(due)
        self.stats.last_read_ms = round((time.perf_counter() - started) * 1000, 1)
        self.stats.paused_nodes = sorted(k for k, n in self.nodes.items() if n.paused)
        return changed, read_ok

    # ---- main loop --------------------------------------------------------
    def _notify(self, changed: set[str], read: set[str]) -> None:
        """A failing parser or entity must never stop polling.

        If the callback raised out of run(), the task would end while
        stats.connected stayed True, freezing stale values on screen.
        """
        try:
            self.on_update(changed, read)
        except Exception as err:  # noqa: BLE001
            self.stats.callback_errors += 1
            self.stats.last_error = f"update callback: {err}"
            _LOGGER.exception("Update callback failed; polling continues")

    def stop(self) -> None:
        self._stop.set()

    async def _sleep(self, seconds: float) -> bool:
        """Sleep unless stopped. Returns True if stop was asked."""
        try:
            await asyncio.wait_for(self._stop.wait(), max(0.0, seconds))
        except asyncio.TimeoutError:
            return False
        return True

    def _mark_all_unavailable(self) -> set[str]:
        changed = set()
        for node in self.nodes.values():
            if node.ok:
                changed.add(node.key)
            node.ok, node.value, node.status = False, None, "Not connected"
        return changed

    async def run(self) -> None:
        last_tick = -1
        while not self._stop.is_set():
            # Rule 6: connect / reconnect with back-off.
            if not self.client.connected:
                try:
                    await self.client.connect()
                except (CannotConnect, AuthFailed) as err:
                    self.stats.last_error = str(err)
                    wait = BACKOFF_STEPS[min(self._backoff_i, len(BACKOFF_STEPS) - 1)]
                    self._backoff_i += 1
                    _LOGGER.debug("Connect to %s failed (%s); retry in %s s",
                                  self.client.url, err, wait)
                    if await self._sleep(wait):
                        break
                    continue
                if self._backoff_i or self._was_connected:
                    self.stats.reconnects += 1
                self._was_connected = True
                self._backoff_i = 0
                self.stats.connected = True
                self.stats.last_error = None
                for node in self.nodes.values():  # read everything once
                    node.next_due = 0
                self._notify({"__connection__"}, set())

            tick = int(self._clock() - self._t0)
            if last_tick >= 0 and tick > last_tick + 1:
                self.stats.skipped_ticks += tick - last_tick - 1  # Rule 4
            last_tick = tick
            try:
                changed, read_ok = await self.poll_once(tick)
            except asyncio.CancelledError:
                raise
            except Exception as err:  # noqa: BLE001 - any failure = lost link
                _LOGGER.warning("Lost connection to %s: %s", self.client.url, err)
                self.stats.connected = False
                self.stats.last_error = str(err) or type(err).__name__
                await self.client.disconnect()
                self._notify(self._mark_all_unavailable() | {"__connection__"}, set())
                continue
            if changed or read_ok:
                self._notify(changed, read_ok)
            # Sleep to the start of the next whole second (shared tick grid).
            next_at = self._t0 + tick + 1
            if await self._sleep(next_at - self._clock()):
                break
        await self.client.disconnect()
        self.stats.connected = False
