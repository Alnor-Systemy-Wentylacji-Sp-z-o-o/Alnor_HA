"""Small asynchronous Modbus TCP client used by the Alnor integration."""
from __future__ import annotations

import asyncio
import struct
from collections.abc import Iterable

from .exceptions import (AlnorModbusError, AlnorSettingVerificationError,
                         AlnorConnectionError, AlnorProtocolError, AlnorValidationError)

from .const import (
    REG_SETTING_READ_TAG,
    REG_SETTING_READ_VALUE,
    REG_SETTING_WRITE_STATUS,
    REG_SETTING_WRITE_TAG,
)


class AlnorModbusClient:
    """Minimal Modbus TCP client with serialized access to the BRDG."""

    def __init__(self, host: str, port: int = 502, timeout: float = 3.0) -> None:
        if not host.strip() or not 1 <= port <= 65535 or timeout <= 0:
            raise AlnorValidationError("Host, TCP port or timeout is invalid")
        self.host = host
        self.port = port
        self.timeout = timeout
        self._lock = asyncio.Lock()
        self._transaction_id = 0

    def _next_transaction_id(self) -> int:
        self._transaction_id = (self._transaction_id + 1) & 0xFFFF
        if self._transaction_id == 0:
            self._transaction_id = 1
        return self._transaction_id

    async def _request(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        unit_id: int,
        function: int,
        payload: bytes,
    ) -> bytes:
        transaction_id = self._next_transaction_id()
        pdu = bytes([function]) + payload
        mbap = struct.pack(">HHHB", transaction_id, 0, len(pdu) + 1, unit_id)
        writer.write(mbap + pdu)
        await writer.drain()

        header = await asyncio.wait_for(reader.readexactly(7), timeout=self.timeout)
        rx_tid, protocol_id, length, rx_unit = struct.unpack(">HHHB", header)
        if not 2 <= length <= 254:
            raise AlnorProtocolError("Invalid Modbus TCP response length")
        if rx_tid != transaction_id or protocol_id != 0 or rx_unit != unit_id:
            raise AlnorProtocolError("Invalid Modbus TCP response header")

        response = await asyncio.wait_for(
            reader.readexactly(length - 1), timeout=self.timeout
        )
        if response[0] == (function | 0x80):
            code = response[1] if len(response) > 1 else -1
            address = int.from_bytes(payload[:2], "big")
            count = int.from_bytes(payload[2:4], "big") if function in (3, 16) else 1
            error = AlnorProtocolError(
                f"Modbus exception {code} (Unit ID {unit_id}, FC{function:02d}, "
                f"register {address}, register count {count})",
                exception_code=code, unit_id=unit_id, function=function,
                address=address, count=count,
            )
            raise error
        if response[0] != function:
            raise AlnorProtocolError("Unexpected Modbus function code")
        return response[1:]

    async def _read_holding_locked(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        unit_id: int,
        address: int,
        count: int,
    ) -> list[int]:
        body = await self._request(
            reader,
            writer,
            unit_id,
            3,
            struct.pack(">HH", address, count),
        )
        if not body or body[0] != count * 2 or len(body) != 1 + count * 2:
            raise AlnorProtocolError("Invalid holding-register response")
        return list(struct.unpack(f">{count}H", body[1:]))

    async def _write_single_locked(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        unit_id: int,
        address: int,
        value: int,
    ) -> None:
        body = await self._request(
            reader,
            writer,
            unit_id,
            6,
            struct.pack(">HH", address, value),
        )
        if body != struct.pack(">HH", address, value):
            raise AlnorProtocolError("Write confirmation does not match request")

    async def _write_multiple_locked(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        unit_id: int,
        address: int,
        values: list[int],
    ) -> None:
        payload = struct.pack(">HHB", address, len(values), len(values) * 2)
        payload += struct.pack(f">{len(values)}H", *values)
        body = await self._request(reader, writer, unit_id, 16, payload)
        expected = struct.pack(">HH", address, len(values))
        if body != expected:
            raise AlnorProtocolError(
                "Write-multiple confirmation does not match request"
            )

    @staticmethod
    async def _close_writer(writer: asyncio.StreamWriter | None) -> None:
        if writer is None:
            return
        writer.close()
        try:
            await writer.wait_closed()
        except OSError:
            pass

    @staticmethod
    def _validate_range(unit_id: int, address: int, count: int, limit: int) -> None:
        if (type(unit_id) is not int or not 1 <= unit_id <= 247
                or type(address) is not int or not 0 <= address <= 65535
                or type(count) is not int or not 1 <= count <= limit
                or address + count > 65536):
            raise AlnorValidationError("Invalid unit ID, register address or register count")

    async def read_batch(
        self, requests: Iterable[tuple[str, int, int, int]]
    ) -> dict[str, list[int]]:
        """Read named ranges (unit, documented register address, count), all-or-error."""
        requests = list(requests)
        for _, unit_id, address, count in requests:
            self._validate_range(unit_id, address, count, 125)
        if not requests:
            return {}
        async with self._lock:
            writer: asyncio.StreamWriter | None = None
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, self.port), timeout=self.timeout
                )
                result: dict[str, list[int]] = {}
                for key, unit_id, address, count in requests:
                    result[key] = await self._read_holding_locked(
                        reader, writer, unit_id, address, count
                    )
                return result
            except (
                OSError,
                asyncio.TimeoutError,
                asyncio.IncompleteReadError,
                struct.error,
            ) as err:
                raise (AlnorProtocolError if isinstance(err, struct.error) else AlnorConnectionError)(str(err)) from err
            finally:
                await self._close_writer(writer)

    async def write_register(self, unit_id: int, address: int, value: int) -> None:
        """Write one holding register using function 06."""
        self._validate_range(unit_id, address, 1, 1)
        if type(value) is not int or not 0 <= value <= 0xFFFF:
            raise AlnorValidationError("Register value must be between 0 and 65535")
        async with self._lock:
            writer: asyncio.StreamWriter | None = None
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, self.port), timeout=self.timeout
                )
                await self._write_single_locked(
                    reader, writer, unit_id, address, value
                )
            except (
                OSError,
                asyncio.TimeoutError,
                asyncio.IncompleteReadError,
                struct.error,
            ) as err:
                raise (AlnorProtocolError if isinstance(err, struct.error) else AlnorConnectionError)(str(err)) from err
            finally:
                await self._close_writer(writer)

    async def write_registers(
        self, unit_id: int, address: int, values: list[int]
    ) -> None:
        """Write consecutive holding registers using function 16."""
        if not values:
            raise AlnorValidationError("At least one register value is required")
        if len(values) > 123:
            raise AlnorValidationError("A Modbus request can write at most 123 registers")
        self._validate_range(unit_id, address, len(values), 123)
        if any(type(value) is not int or not 0 <= value <= 0xFFFF for value in values):
            raise AlnorValidationError("Register values must be between 0 and 65535")

        async with self._lock:
            writer: asyncio.StreamWriter | None = None
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, self.port), timeout=self.timeout
                )
                await self._write_multiple_locked(
                    reader, writer, unit_id, address, values
                )
            except (
                OSError,
                asyncio.TimeoutError,
                asyncio.IncompleteReadError,
                struct.error,
            ) as err:
                raise (AlnorProtocolError if isinstance(err, struct.error) else AlnorConnectionError)(str(err)) from err
            finally:
                await self._close_writer(writer)

    async def read_setting_by_tag(
        self,
        unit_id: int,
        tag: int,
        *,
        expected_data_type: int | None = None,
        response_timeout: float = 20.0,
    ) -> list[int]:
        """Read one generic RF setting atomically by its setting tag.

        The 409xx setting area is a shared mailbox. Selecting the tag and reading
        its result must therefore stay under one lock and one TCP connection so a
        concurrent coordinator request cannot replace the selected tag. The RF
        answer is asynchronous, so the method compares the mailbox with its
        pre-trigger contents and allows it time to update.
        """
        self._validate_range(unit_id, 0, 1, 1)
        if not 1 <= tag <= 0xFFFF:
            raise AlnorValidationError("Setting tag must be between 1 and 65535")

        async with self._lock:
            writer: asyncio.StreamWriter | None = None
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, self.port), timeout=self.timeout
                )
                try:
                    baseline = await self._read_holding_locked(
                        reader, writer, unit_id, REG_SETTING_READ_VALUE, 10
                    )
                except AlnorModbusError as err:
                    if err.exception_code != 5:
                        raise
                    # The BRDG may ACK an uninitialized mailbox. Still select
                    # the tag: requiring a baseline here prevents the first RF
                    # request from ever being sent.
                    baseline = None
                await self._write_single_locked(
                    reader, writer, unit_id, REG_SETTING_READ_TAG, tag
                )

                loop = asyncio.get_running_loop()
                started = loop.time()
                last = baseline
                # The service tool trace shows that an RF setting response may
                # arrive roughly 10 seconds after writing register 40911.  The
                # previous 8-second timeout therefore expired before VMD had
                # answered, leaving the Number entity without a value.
                while True:
                    await asyncio.sleep(0.50)
                    try:
                        last = await self._read_holding_locked(
                            reader, writer, unit_id, REG_SETTING_READ_VALUE, 10
                        )
                    except AlnorModbusError as err:
                        if err.exception_code != 5:
                            raise
                        # ACK means the asynchronous result is not ready yet.
                        # Poll only; do not resend the tag or restart the clock.
                        if loop.time() - started >= response_timeout:
                            raise AlnorProtocolError(
                                f"Timed out reading setting tag {tag}; "
                                "BRDG still reports ACK (Modbus exception 5)",
                                exception_code=5, unit_id=unit_id, function=3,
                                address=REG_SETTING_READ_VALUE, count=10,
                            ) from err
                        continue
                    elapsed = loop.time() - started
                    # _read_holding_locked validated exactly ten registers.
                    data_type = last[8] & 0xFF
                    setting_count = last[9]
                    # 0x00 is a valid UINT8 setting type (e.g. steering tag 145).
                    mailbox_valid = bool(setting_count)

                    if expected_data_type is not None:
                        # A changed mailbox with the expected type is the requested
                        # response. If the new response is byte-for-byte identical
                        # to the baseline (for example tags 149 and 150 both equal
                        # 100%), wait a full RF response window before accepting it.
                        if mailbox_valid and data_type == expected_data_type and (
                            last != baseline or elapsed >= 10.0
                        ):
                            return last
                    elif mailbox_valid and (last != baseline or elapsed >= 10.0):
                        return last

                    if elapsed >= response_timeout:
                        raise AlnorProtocolError(
                            f"Timed out reading setting tag {tag}; "
                            f"data_type=0x{data_type:02X}, count={setting_count}"
                        )
            except (
                OSError,
                asyncio.TimeoutError,
                asyncio.IncompleteReadError,
                struct.error,
            ) as err:
                raise (AlnorProtocolError if isinstance(err, struct.error) else AlnorConnectionError)(str(err)) from err
            finally:
                await self._close_writer(writer)

    async def write_setting_by_tag(
        self,
        unit_id: int,
        tag: int,
        low_word: int,
        high_word: int = 0,
        *,
        status_timeout: float = 30.0,
    ) -> None:
        """Atomically write one generic RF setting and wait for BRDG status."""
        self._validate_range(unit_id, 0, 1, 1)
        if not 1 <= tag <= 0xFFFF:
            raise AlnorValidationError("Setting tag must be between 1 and 65535")
        if not 0 <= low_word <= 0xFFFF or not 0 <= high_word <= 0xFFFF:
            raise AlnorValidationError("Setting words must be between 0 and 65535")

        async with self._lock:
            writer: asyncio.StreamWriter | None = None
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, self.port), timeout=self.timeout
                )
                # Remember the previous status. Register 40954 can retain value
                # 2 from an older transaction; accepting it immediately would make
                # us verify the setting before the new RF write has actually run.
                baseline_status = (
                    await self._read_holding_locked(
                        reader, writer, unit_id, REG_SETTING_WRITE_STATUS, 1
                    )
                )[0]

                # Match the Alnor BRDG service tool exactly. Generic setting
                # writes are one atomic FC16 transaction starting at 40949:
                #   40949 = setting tag low word
                #   40950 = setting tag high word (zero for tags 149/150)
                #   40951 = value low word
                #   40952 = value high word
                # Splitting the value and tag into separate Modbus requests does
                # not reliably trigger the VMD setting write.
                await self._write_multiple_locked(
                    reader,
                    writer,
                    unit_id,
                    REG_SETTING_WRITE_TAG,
                    [tag, 0, low_word, high_word],
                )

                loop = asyncio.get_running_loop()
                started = loop.time()
                deadline = started + status_timeout
                observed_new_state = False
                await asyncio.sleep(0.25)
                while True:
                    status = (
                        await self._read_holding_locked(
                            reader,
                            writer,
                            unit_id,
                            REG_SETTING_WRITE_STATUS,
                            1,
                        )
                    )[0]
                    elapsed = loop.time() - started
                    if status != baseline_status or status in (0, 1, 3):
                        observed_new_state = True
                    if status == 2 and (observed_new_state or elapsed >= 2.0):
                        return
                    if status == 3:
                        raise AlnorProtocolError(
                            f"BRDG reported an error while writing setting tag {tag}"
                        )
                    if loop.time() >= deadline:
                        raise AlnorProtocolError(
                            f"Timed out while writing setting tag {tag}; status={status}"
                        )
                    await asyncio.sleep(0.50)
            except (
                OSError,
                asyncio.TimeoutError,
                asyncio.IncompleteReadError,
                struct.error,
            ) as err:
                raise (AlnorProtocolError if isinstance(err, struct.error) else AlnorConnectionError)(str(err)) from err
            finally:
                await self._close_writer(writer)
