"""Network reachability checks without HA network discovery policy."""
import asyncio

async def tcp_port_open(host: str, port: int, timeout: float = 0.35) -> bool:
    """Quickly test whether a TCP port accepts a connection."""
    writer: asyncio.StreamWriter | None = None
    try:
        _reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port), timeout=timeout
        )
        return True
    except (OSError, asyncio.TimeoutError):
        return False
    finally:
        if writer is not None:
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass
