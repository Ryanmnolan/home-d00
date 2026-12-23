"""asyncua transport for Home-D00 writes: one short session per command."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import Any

from asyncua import Client, ua

from .write_core import Refused

_KINDS = {"String": ua.VariantType.String, "Boolean": ua.VariantType.Boolean, "Int16": ua.VariantType.Int16}


def _plain(value: Any) -> Any:
    if isinstance(value, ua.LocalizedText):
        return value.Text
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


class UaTransport:
    def __init__(self, client: Client, ns: int, timeout: float) -> None:
        self.client = client
        self.ns = ns
        self.timeout = timeout

    def _id(self, path: str) -> ua.NodeId:
        return ua.NodeId(path, self.ns)

    async def read(self, path: str) -> Any:
        node = self.client.get_node(self._id(path))
        return _plain(await asyncio.wait_for(node.read_value(), self.timeout))

    async def writable(self, path: str) -> str | None:
        node = self.client.get_node(self._id(path))
        try:
            levels = await node.get_user_access_level()
        except ua.UaStatusCodeError as err:
            return f"Cannot read access level of {path}: {err.code_as_name() if hasattr(err, 'code_as_name') else err}"
        if ua.AccessLevel.CurrentWrite not in levels:
            return f"{path} is not writable for this OPC UA user"
        return None

    async def write(self, path: str, value: Any, kind: str) -> None:
        node = self.client.get_node(self._id(path))
        dv = ua.DataValue(ua.Variant(value, _KINDS[kind]))
        try:
            await asyncio.wait_for(node.write_attribute(ua.AttributeIds.Value, dv), self.timeout)
        except ua.UaStatusCodeError as err:
            raise Refused(f"Machine refused write to {path}: {type(err).__name__}") from err

    async def call(self, obj: str, method: str, value: Any, kind: str) -> None:
        parent = self.client.get_node(self._id(obj))
        try:
            await asyncio.wait_for(parent.call_method(self._id(method), ua.Variant(value, _KINDS[kind])),
                                   self.timeout)
        except ua.UaStatusCodeError as err:
            raise Refused(f"Machine refused {method.rsplit('/', 1)[-1]} ({value!r}): {type(err).__name__}"
                          f"{await self._method_args(method)}") from err

    async def _method_args(self, method: str) -> str:
        """What the control says the method takes, to put in the error (best effort)."""
        try:
            node = self.client.get_node(self._id(method))
            args = await asyncio.wait_for(node.get_child("0:InputArguments"), self.timeout)
            value = await asyncio.wait_for(args.read_value(), self.timeout)
            text = ", ".join(f"{a.Name}: {a.DataType.to_string()}" for a in value)
            return f". It expects: {text or 'no arguments'}"
        except Exception:  # noqa: BLE001 - only extra detail
            return ""


def connector(host: str, port: int, ns: int, username: str | None, password: str | None, timeout: float):
    @asynccontextmanager
    async def connect():
        client = Client(f"opc.tcp://{host}:{port}", timeout=timeout, watchdog_intervall=30.0)
        client.name = client.description = "Home-D00 (write command)"
        if username:
            client.set_user(username)
            client.set_password(password or "")
        await asyncio.wait_for(client.connect(), timeout + 5)
        try:
            yield UaTransport(client, ns, timeout)
        finally:
            try:
                await asyncio.wait_for(client.disconnect(), 3)
            except Exception:  # noqa: BLE001 - session already gone
                pass
    return connect
