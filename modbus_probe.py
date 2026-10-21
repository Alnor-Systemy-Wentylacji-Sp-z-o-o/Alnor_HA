"""Minimal asynchronous Modbus TCP probe for Alnor BRDG."""
from __future__ import annotations

import asyncio
import struct

from .const import BRDG_PRODUCT_ID, BRDG_UNIT_ID, PRODUCT_REGISTER


async def probe_brdg(host: str, port: int = 502, timeout: float = 2.5) -> bool:
    """Return True when host answers as an Alnor BRDG-02EM23."""
    writer: asyncio.StreamWriter | None = None
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port), timeout=timeout
        )

        transaction_id = 1
        function = 3
        quantity = 2
        pdu = struct.pack(">BHH", function, PRODUCT_REGISTER, quantity)
        mbap = struct.pack(">HHHB", transaction_id, 0, len(pdu) + 1, BRDG_UNIT_ID)
        writer.write(mbap + pdu)
        await writer.drain()

        header = await asyncio.wait_for(reader.readexactly(7), timeout=timeout)
        rx_tid, rx_pid, length, rx_uid = struct.unpack(">HHHB", header)
        if (
            rx_tid != transaction_id
            or rx_pid != 0
            or rx_uid != BRDG_UNIT_ID
            or length < 2
        ):
            return False

        payload = await asyncio.wait_for(reader.readexactly(length - 1), timeout=timeout)
        if len(payload) < 6 or payload[0] != function or payload[1] != 4:
            return False

        low_word, high_word = struct.unpack(">HH", payload[2:6])
        return (low_word | (high_word << 16)) == BRDG_PRODUCT_ID
    except (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError, struct.error):
        return False
    finally:
        if writer is not None:
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass
