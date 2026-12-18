"""A fake Brother CNC-D00 OPC UA server: 20 simulated nodes under ns=3.

Counts Read and Write service calls so tests can prove reads are batched and
that nothing is ever written.
"""

import asyncio
import logging

from asyncua import Server, ua

STATS = {"reads": 0, "sizes": [], "writes": 0, "calls": 0}

ALARM_SLOT = "04" + "2004" + "0" * 16  # NC2004 user parameter data error
BLANK = " " * 22

TAG_VALUES = {
    "Panel/Data/PANEL": "K01,2,0,1,0,0,0,1,0\r\nD01,1,0,0\r\nS01,100,90,110,0,0,1,1\r\n",
    "NC/MemoryOperation/MEM": "A01,'/','O1000',1",
    "NC/System/PDSP": "L01,0\r\nG01,01,17,22,40,43,50,501,54,64,67,69,80,90,94,97,98,0,321\r\nM01,03,08,97\r\nP01,-125.450,-210.200,-185.000,90,45,0,0,0,0,0,0,0\r\nP02,25,50,12,90,45,0,0,0,0,0,0,0\r\nP03,25.400,50.800,-12.700,90,45,0,0,0,0,0,0,0\r\nP04,0,12.5,0,0,0,0,0,0,0,0,0,0\r\nX01,1200,8000,1,12,13,5",
    "NC/ProductionMonitor/WKCNTR": "A01,3,12,50,0\r\nA02,1,125,200,0\r\nA03,2,42,100,0\r\nA04,4,8,25,0\r\nB01,0,9,30,0\r\nB02,0,10,30,0\r\nB03,0,11,30,0\r\nB04,0,12,30,0",
    "NC/Alarm/ALARM": "E01," + ",".join([ALARM_SLOT] + [BLANK] * 35),
    "ATC/Data/ATCTLD": "\r\n".join(f"M{i:02d},{0 if i == 6 else (i - 1) + 10}" for i in range(2, 30)),
    "Resources/DataBank/TOLN": "\r\n".join([
        "T012,123.4560,0.0000,5.0000,0.0000,1,100,10,57,'ENDMILL 10  ',250.0,0.1,8000,1200,16000,0,0,1,0,0,0,0,0,50.0",
        "T014,98.1000,0.0000,3.0000,0.0000,1,100,10,80,'DRILL 6     '",
        "T016,110.0000,0.0000,4.0000,0.0000,1,100,10,99,'TAP M8, FINE'",
    ]),
}


TAG_VALUES.update({
    "NC/ProductionMonitor/PRDD2": "L01,000000428,000000342,086,000001000,000000850,150,O1000,O2000,'/','/',0,0,0,0,12\r\nQ01,20261215140000,000000428,000000342,086,O1000,'/'",
    "NC/MemoryOperation/RunningProgram": ["O1001", "O1000", "120"],
    "NC/ProductionMonitor/PRDD3": "C01,20261215140000,3,0,O1000,'/',0\r\nB0001,20261215135900,2,0,,'/',0",
    "NC/ProductionMonitor/MONTR": "P01,O1000,O2000,'/','/'\r\nT01,000100000,000200000,000010000\r\nC01,3,12,50,0",
    "NC/ProductionMonitor/MAINTC": "Q01,10,'ATC check',1,1,100,200",
    "NC/ProductionMonitor/MSRRSD": "C01,0\r\nD01,20261215140000,1.25,2.5,3.75,0,1,0,7",
    "NC/SupportApplication/EPLOG": "A01," + ",".join(["20261215120000,00100"]*24) + "\r\nD001,2026121514," + ",".join(["00005"]*24),
    "NC/Alarm/LOG": "B0001,20261215140000,042004,0,0,O1000,O2000,120,2,0,0,'/','/'",
    "NC/Alarm/LOGBK": "B0101,20261214140000,042004,0,0,O1000,O2000,100,2,0,0,'/','/'",
    "Resources/DataBank/POSN": "G054,1.25,2.5,3.75,0,0,0\r\nX001,10,20,30,0,0,0",
    "Resources/DataBank/MCRS": "C500,12.345\r\nC501,-4.25",
    "NC/System/VER": "M01,'SIM-D00'\r\nV01,'SIM-0.4.0','MAIN','LOCAL'",
    "NC/System/OperationTime": "00010101",
})


async def build(port: int = 48400):
    server = Server()
    await server.init()
    server.set_endpoint(f"opc.tcp://127.0.0.1:{port}")
    await server.register_namespace("http://brother.example/types")
    idx = await server.register_namespace("http://brother.example/cnc")
    assert idx == 3, idx
    root = await server.nodes.objects.add_object(ua.NodeId("Brother", idx), "Brother")
    nodes = {}
    for path, value in TAG_VALUES.items():
        name = path.split("/")[-1]
        nodes[path] = await root.add_variable(ua.NodeId(path, idx), name, value)
    # Write targets that exist on the real machine; the integration must never touch them.
    nodes["NC/System/Mode"] = await root.add_variable(ua.NodeId("NC/System/Mode", idx), "Mode", "MEM")
    await nodes["NC/System/Mode"].set_writable()

    svc = server.iserver.attribute_service
    orig_read = svc.read

    def counting_read(params):
        STATS["reads"] += 1
        STATS["sizes"].append(len(params.NodesToRead))
        return orig_read(params)

    svc.read = counting_read
    _install_request_counter()
    return server, idx, nodes


class _Counter(logging.Handler):
    """Counts Write / Call (method) service requests as the server receives them."""

    def emit(self, record):
        text = record.getMessage()
        if text.startswith("Write request"):
            STATS["writes"] += 1
        elif text.startswith("Call request"):
            STATS["calls"] += 1


def _install_request_counter():
    log = logging.getLogger("asyncua.server.uaprocessor")
    if not any(isinstance(h, _Counter) for h in log.handlers):
        log.addHandler(_Counter())
    if log.getEffectiveLevel() > logging.INFO:
        log.setLevel(logging.INFO)


if __name__ == "__main__":
    async def main():
        server, _, _ = await build()
        async with server:
            print("fake Brother on opc.tcp://127.0.0.1:48400")
            await asyncio.Event().wait()
    asyncio.run(main())
