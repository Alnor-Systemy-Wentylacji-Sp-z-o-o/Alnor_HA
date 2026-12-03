"""Device register maps, decoding and operations independent of Home Assistant."""
from __future__ import annotations

import asyncio
import logging
import math
import struct
from .decoding import decode_firmware_version
from collections.abc import Awaitable, Callable
from typing import Any

from .const import (
    BRDG_PRODUCT_ID, BRDG_UNIT_ID, BRDG_FIRMWARE_REGISTER, PRODUCT_REGISTER,
    RF_UNIQUE_ADDRESS_REGISTER, REG_BIND_PRODUCT, REG_BIND_ACTION,
    REG_BINDING_STATUS, REG_BOUND_COUNT, REG_BOUND_UIDS, BIND_ABORT,
    VMD_PRODUCTS, VMI_CO2_SENSOR_PRODUCTS, VMS_CO2_SENSOR_PRODUCTS,
    HUMIDITY_SENSOR_PRODUCTS, BOOST_SUPPLY_TAG, BOOST_EXHAUST_TAG,
    GENERIC_PERCENT_DATA_TYPE, GENERIC_PERCENT_RESOLUTION,
)
from .modbus_client import AlnorModbusClient
from .exceptions import AlnorModbusError, AlnorSettingVerificationError, AlnorValidationError, AlnorProtocolError

_LOGGER = logging.getLogger(__name__)

SPEED_REGISTERS = {
    "standby_supply": 42001, "standby_exhaust": 42002,
    "low_supply": 42003, "low_exhaust": 42004,
    "medium_supply": 42005, "medium_exhaust": 42006,
    "high_supply": 42007, "high_exhaust": 42008,
}
FLOW_SETTING_TAGS = dict(zip((*SPEED_REGISTERS, "boost_supply", "boost_exhaust"), range(252, 262), strict=True))
FAN_STEERING_TAG = 145
ABSOLUTE_MAXIMUM_FLOW_TAG = 135
FLOW_STEERING_METHODS = frozenset({1, 2, 4})


def _decode_flow_setting(words: list[int]) -> dict[str, float | int]:
    """Decode the RF mailbox representation, not the PRS BMS FLOAT32 type.

    Remote Access rev22 Appendix A: RF settings carry their own data type.
    UINT16/UINT32 at 0.1 resolution and FLOAT32 are accepted for flow values.
    """
    if len(words) != 10 or not words[9]:
        raise AlnorProtocolError("Incomplete flow setting response")
    data_type = words[8] & 0xFF
    if data_type not in (0x11, 0x21, 0xF0):
        raise AlnorProtocolError(f"Unsupported flow data type 0x{data_type:02X}")
    values = [_generic_uint32(words, offset) for offset in (0, 2, 4, 6)]
    if data_type == 0xF0:
        decoded = [struct.unpack('<f', struct.pack('<I', value))[0] for value in values]
    else:
        decoded = [value * 0.1 for value in values]
    value, minimum, maximum, step = decoded
    if not all(math.isfinite(item) for item in decoded) or not (0 <= minimum <= value <= maximum <= 1000 and step > 0):
        raise AlnorProtocolError("Invalid flow setting limits or value")
    return dict(value=round(value, 3), minimum=round(minimum, 3),
                maximum=round(maximum, 3), step=round(step, 3), data_type=data_type)

def _product_id(words: list[int]) -> int:
    return words[0] | (words[1] << 16)

def _float32(words: list[int], offset: int) -> float | None:
    """Decode Alnor low-word-first IEEE754 float."""
    low_word = words[offset]
    high_word = words[offset + 1]
    if low_word == 0x7FFF or high_word == 0x7FFF:
        return None
    return round(struct.unpack(">f", struct.pack(">HH", high_word, low_word))[0], 2)

def _generic_uint32(words: list[int], offset: int) -> int:
    """Decode a generic-setting value stored low-word first."""
    return int(words[offset]) | (int(words[offset + 1]) << 16)

def _decode_generic_percent_setting(words: list[int]) -> dict[str, float | int]:
    """Decode a generic 0x0F percentage setting returned by registers 40901-40910."""
    if len(words) != 10:
        raise AlnorProtocolError("Generic setting response must contain 10 registers")
    data_type = int(words[8]) & 0xFF
    if data_type != GENERIC_PERCENT_DATA_TYPE:
        raise AlnorProtocolError(
            f"Unsupported generic percentage data type 0x{data_type:02X}"
        )
    return {
        "value": round(_generic_uint32(words, 0) * GENERIC_PERCENT_RESOLUTION, 1),
        "minimum": round(_generic_uint32(words, 2) * GENERIC_PERCENT_RESOLUTION, 1),
        "maximum": round(_generic_uint32(words, 4) * GENERIC_PERCENT_RESOLUTION, 1),
        "step": round(_generic_uint32(words, 6) * GENERIC_PERCENT_RESOLUTION, 1),
        "data_type": data_type,
    }

class AlnorDeviceApi:
    """Read device snapshots and issue commands using one shared transport.

    A client provider follows host recovery without retaining the old client.
    Optional write callbacks let an adapter retain its recovery policy.
    """

    def __init__(self, get_client: Callable[[], AlnorModbusClient], *,
                 write_register: Callable[..., Awaitable[None]] | None = None,
                 write_registers: Callable[..., Awaitable[None]] | None = None) -> None:
        self._get_client = get_client
        self._write_one = write_register
        self._write_many = write_registers
        self._vmd_mode_locks: dict[int, asyncio.Lock] = {}

    @property
    def client(self) -> AlnorModbusClient:
        return self._get_client()

    async def async_write_register(self, uid: int, address: int, value: int) -> None:
        await (self._write_one or self.client.write_register)(uid, address, value)

    async def async_write_registers(self, uid: int, address: int, values: list[int]) -> None:
        await (self._write_many or self.client.write_registers)(uid, address, values)

    async def read_hub(self) -> dict[str, Any]:
        data = await self.client.read_batch([
            ('product', BRDG_UNIT_ID, PRODUCT_REGISTER, 2),
            ('firmware', BRDG_UNIT_ID, BRDG_FIRMWARE_REGISTER, 1),
            ('binding', BRDG_UNIT_ID, REG_BINDING_STATUS, 2),
        ])
        if _product_id(data['product']) != BRDG_PRODUCT_ID:
            raise AlnorProtocolError('The configured host is not an Alnor BRDG-02EM23')
        raw = int(data['firmware'][0])
        status, count = data['binding']
        count = min(count, 32)
        uids = []
        if count:
            result = await self.client.read_batch([('uids', BRDG_UNIT_ID, REG_BOUND_UIDS, count)])
            uids = [uid for uid in result['uids'] if 2 <= uid <= 247]
        return dict(**decode_firmware_version(raw),
                    binding_status=status, reported_bound_count=count, uids=uids)

    async def read_identity(self, uid: int) -> tuple[int, int]:
        data = await self.client.read_batch([('identity', uid, RF_UNIQUE_ADDRESS_REGISTER, 4)])
        words = data['identity']
        return _product_id(words[:2]), _product_id(words[2:4])

    async def start_binding(self, uid: int, product_id: int, binding_type: int) -> None:
        if not 2 <= uid <= 247 or binding_type not in (1, 3):
            raise AlnorValidationError('Invalid binding UID or type')
        await self.async_write_registers(BRDG_UNIT_ID, REG_BIND_PRODUCT,
                                        [product_id & 0xFFFF, (product_id >> 16) & 0xFFFF])
        await asyncio.sleep(0.3)
        await self.async_write_register(BRDG_UNIT_ID, REG_BIND_ACTION, (uid << 8) | binding_type)

    async def abort_binding(self) -> None:
        await self.async_write_register(BRDG_UNIT_ID, REG_BIND_ACTION, BIND_ABORT)

    async def reset_filter(self, uid: int) -> None:
        await self.async_write_register(uid, 42000, 0)

    async def set_speed_setting(self, uid: int, key: str, value: int) -> None:
        if key not in SPEED_REGISTERS or type(value) is not int or not 0 <= value <= 100:
            raise AlnorValidationError('Invalid speed setting')
        await self.async_write_register(uid, SPEED_REGISTERS[key], value)

    async def set_bypass(self, uid: int, value: int) -> None:
        if value not in (0, 100, 255):
            raise AlnorValidationError('Invalid bypass mode')
        await self.async_write_register(uid, 41550, value)

    async def async_set_vmd_mode(self, uid: int, mode: int, duration: int | None = None) -> None:
        """Serialize ordinary and timed mode commands for the same VMD."""
        if mode not in (0, 1, 2, 3, 4, 5, 7):
            raise AlnorValidationError('Invalid VMD ventilation mode')
        if duration is not None:
            # TODO: confirm 41501 units/type on VMD hardware. Alnor manual v1024
            # lists %/UINT8 for Low but minutes/UINT16 for Medium and High.
            # Low accepts raw 1..255, with no conversion or claimed time unit.
            limit = 255 if mode == 2 else 1080
            if mode not in (2, 3, 4) or type(duration) is not int or not 1 <= duration <= limit:
                raise AlnorValidationError("Invalid timed mode duration")
        async with self._vmd_mode_locks.setdefault(uid, asyncio.Lock()):
            if duration is not None:
                # 41501..41503 are commands: writing the time starts the timed
                # override. A subsequent ordinary 41500 write can cancel it.
                await self.async_write_register(uid, 41501 + mode - 2, duration)
            else:
                # Preserve the existing manual/special command (no timer writes).
                await self.async_write_register(uid, 41500, mode)

    async def read_bound_uids(self) -> list[int]:
        """Read the occupied UID list directly from the BRDG."""
        result = await self.client.read_batch(
            [("bound_count", BRDG_UNIT_ID, REG_BOUND_COUNT, 1)]
        )
        count = min(int(result["bound_count"][0]), 32)
        if not count:
            return []
        uid_data = await self.client.read_batch(
            [("uids", BRDG_UNIT_ID, REG_BOUND_UIDS, count)]
        )
        return [int(uid) for uid in uid_data["uids"] if 2 <= int(uid) <= 247]

    async def read_speed_settings(self, uid: int) -> dict[str, int]:
        """Read VMD mode speed settings, with a per-register fallback.

        Some BRDG/VMD firmware combinations temporarily reject the first
        multi-register read after an entry reload or a fresh RF binding.
        Reading each register separately is slower, but makes the initial
        state deterministic instead of waiting for the first user write.
        """
        keys = (
            "standby_supply",
            "standby_exhaust",
            "low_supply",
            "low_exhaust",
            "medium_supply",
            "medium_exhaust",
            "high_supply",
            "high_exhaust",
        )

        try:
            result = await self.client.read_batch(
                [("speed_settings", uid, 42001, 8)]
            )
            values = result["speed_settings"]
            return dict(zip(keys, values, strict=True))
        except AlnorModbusError as block_error:
            _LOGGER.debug(
                "Block speed-setting read failed for UID %s; trying individual "
                "registers: %s",
                uid,
                block_error,
            )

        values: dict[str, int] = {}
        for offset, key in enumerate(keys):
            register = 42001 + offset
            last_error: AlnorModbusError | None = None
            for attempt in range(3):
                try:
                    result = await self.client.read_batch(
                        [(key, uid, register, 1)]
                    )
                    values[key] = result[key][0]
                    break
                except AlnorModbusError as err:
                    last_error = err
                    if attempt < 2:
                        await asyncio.sleep(0.4 * (attempt + 1))
            else:
                _LOGGER.debug(
                    "Initial speed-setting read failed for UID %s register %s: %s",
                    uid,
                    register,
                    last_error,
                )

        return values

    async def read_device(self, uid: int, product: int) -> dict[str, Any]:
        """Read optional runtime blocks without discarding other successful blocks."""
        device: dict[str, Any] = {}
        # Status registers differ by product family.
        # VMI-02MC02 exposes only 41000 (CO2) and has no 401xx block.
        # VMS-02C05 and VMS-02HB04 expose 40101..40104.
        if product in VMS_CO2_SENSOR_PRODUCTS or product in HUMIDITY_SENSOR_PRODUCTS:
            try:
                status_parts = await self.client.read_batch([
                    ("rf", uid, 40101, 1),
                    ("battery", uid, 40102, 1),
                    ("fault", uid, 40103, 1),
                    ("value_error", uid, 40104, 1),
                ])
                battery = status_parts["battery"][0]
                device.update(
                    rf_status=status_parts["rf"][0],
                    battery_status=None if battery == 0xFFFF else battery,
                    fault_status=status_parts["fault"][0],
                    value_error_status=status_parts["value_error"][0],
                )
            except AlnorModbusError as err:
                _LOGGER.debug("Status read failed for UID %s: %s", uid, err)

        if product in VMI_CO2_SENSOR_PRODUCTS:
            # VMI-02MC02: only register 41000, UINT16 CO2 value [ppm].
            try:
                result = await self.client.read_batch([("co2", uid, 41000, 1)])
                device["co2"] = result["co2"][0]
            except AlnorModbusError as err:
                _LOGGER.debug("VMI-02MC02 CO2 read failed for UID %s: %s", uid, err)

        elif product in VMS_CO2_SENSOR_PRODUCTS:
            # VMS-02C05: 41000 CO2 [ppm], 41001 demand based on CO2 [%].
            try:
                result = await self.client.read_batch([
                    ("co2", uid, 41000, 1),
                    ("ventilation_demand", uid, 41001, 1),
                ])
                raw_co2 = result["co2"][0]
                raw_demand = result["ventilation_demand"][0]
                device["co2_raw"] = raw_co2
                device["co2"] = raw_co2 if raw_co2 < 0x7FFF else None
                device["co2_sensor_error"] = raw_co2 >= 0x8000
                device["ventilation_demand"] = (
                    raw_demand if 0 <= raw_demand <= 100 else None
                )
            except AlnorModbusError as err:
                _LOGGER.debug("VMS-02C05 live-data read failed for UID %s: %s", uid, err)

        elif product in HUMIDITY_SENSOR_PRODUCTS:
            # VMS-02HB04 register map:
            # 41000-41001 FLOAT32 indoor temperature [deg C]
            # 41002       UINT16  indoor relative humidity [%]
            # 41003-41004 FLOAT32 dew point [deg C]
            # 41005       UINT16  ventilation demand based on RH [%]
            # FLOAT32 values use the Alnor low-word-first word order.
            try:
                live = await self.client.read_batch(
                    [
                        ("temperature", uid, 41000, 2),
                        ("humidity", uid, 41002, 1),
                        ("dew_point", uid, 41003, 2),
                        ("ventilation_demand", uid, 41005, 1),
                    ]
                )
                temperature = _float32(live["temperature"], 0)
                dew_point = _float32(live["dew_point"], 0)
                raw_rh = live["humidity"][0]
                raw_demand = live["ventilation_demand"][0]

                device["temperature"] = (
                    temperature
                    if temperature is not None and temperature > -273.15
                    else None
                )
                device["humidity_raw"] = raw_rh
                device["humidity"] = raw_rh if 0 <= raw_rh <= 100 else None
                device["humidity_sensor_error"] = raw_rh > 100
                device["dew_point"] = (
                    dew_point
                    if dew_point is not None and dew_point > -273.15
                    else None
                )
                device["ventilation_demand"] = (
                    raw_demand if 0 <= raw_demand <= 100 else None
                )
            except (AlnorModbusError, IndexError, struct.error) as err:
                _LOGGER.debug("VMS-02HB04 live-data read failed for UID %s: %s", uid, err)

        elif product in VMD_PRODUCTS:
            # VMD runtime data. Each optional block is isolated because some
            # firmware versions temporarily reject unavailable registers.
            try:
                live_data = await self.client.read_batch(
                    [("live", uid, 41000, 28)]
                )
                live = live_data["live"]
                device.update(
                    actual_mode=live[0],
                    exhaust_fan=live[1],
                    supply_fan=live[2],
                    error_code=live[3],
                    timer_remaining=live[4],
                    indoor_temperature=_float32(live, 5),
                    outdoor_temperature=_float32(live, 7),
                    exhaust_temperature=_float32(live, 9),
                    supply_temperature=_float32(live, 11),
                    preheater_demand=None if live[13] == 0x00EF else live[13],
                    filter_dirty=bool(live[14]),
                    defrost=bool(live[15]),
                    bypass_position=live[16],
                    indoor_humidity=None if live[17] == 0x00EF else live[17],
                    outdoor_humidity=None if live[18] == 0x00EF else live[18],
                    supply_flow=_float32(live, 19),
                    exhaust_flow=_float32(live, 21),
                    air_quality=None if live[23] == 0x00EF else live[23],
                    co2=None if live[25] == 0x7FFF or live[25] >= 0x8000 else live[25],
                    secondary_heater_demand=None if live[26] == 0x00EF else live[26],
                    capabilities=live[27],
                )
            except AlnorModbusError as err:
                _LOGGER.warning("Live-data read failed for UID %s: %s", uid, err)

            try:
                filter_result = await self.client.read_batch(
                    [("filter", uid, 41040, 5)]
                )
                filter_data = filter_result["filter"]
                device.update(
                    filter_days=filter_data[0],
                    filter_period=filter_data[1],
                    filter_percent=filter_data[2],
                    exhaust_rpm=filter_data[3],
                    supply_rpm=filter_data[4],
                )
            except AlnorModbusError as err:
                _LOGGER.debug("Filter-data read failed for UID %s: %s", uid, err)

            try:
                requested = await self.client.read_batch(
                    [("requested_mode", uid, 41500, 1)]
                )
                device["requested_mode"] = requested["requested_mode"][0]
            except AlnorModbusError as err:
                _LOGGER.debug("Requested-mode read failed for UID %s: %s", uid, err)

            try:
                bypass = await self.client.read_batch(
                    [("requested_bypass", uid, 41550, 1)]
                )
                value = bypass["requested_bypass"][0]
                device["requested_bypass_mode"] = (
                    value if value in (0, 100, 255) else None
                )
            except AlnorModbusError as err:
                device["requested_bypass_mode"] = None
                _LOGGER.debug("Bypass-mode read failed for UID %s: %s", uid, err)

        return device

    async def read_fan_steering_method(self, uid: int) -> int:
        """Read PRS v35 tag 145; never infer CF from a stopped fan's flow."""
        # Inspect the returned RF type instead of waiting for one assumed width.
        # Appendix A defines unsigned integers with unit resolution at 00/10/20.
        words = await self.client.read_setting_by_tag(uid, FAN_STEERING_TAG)
        if len(words) != 10:
            raise AlnorProtocolError(f"Incomplete fan steering response: {words}")
        raw = _generic_uint32(words, 0)
        if words[8] not in (0x00, 0x10, 0x20) or not words[9] or not 0 <= raw <= 4:
            raise AlnorProtocolError(
                f"Invalid fan steering response: type=0x{words[8]:02X}, value={raw}, count={words[9]}"
            )
        return raw

    async def read_flow_setting(self, uid: int, tag: int) -> dict[str, float | int]:
        """Read PRS v35 flow tags with their RF value, limits and resolution."""
        if tag not in (*FLOW_SETTING_TAGS.values(), ABSOLUTE_MAXIMUM_FLOW_TAG):
            raise AlnorValidationError("Unsupported flow setting tag")
        return _decode_flow_setting(await self.client.read_setting_by_tag(uid, tag))

    async def write_flow_setting(self, uid: int, tag: int, value: float) -> float:
        """Write a flow tag in m³/h, respecting the returned RF encoding."""
        if tag not in FLOW_SETTING_TAGS.values():
            raise AlnorValidationError("Unsupported writable flow tag")
        setting = await self.read_flow_setting(uid, tag)
        if type(value) not in (int, float) or not math.isfinite(value) or not setting['minimum'] <= value <= setting['maximum']:
            raise AlnorValidationError("Flow value is outside the setting limits")
        normalized = round(setting['minimum'] + round((value - setting['minimum']) / setting['step']) * setting['step'], 3)
        if not setting['minimum'] <= normalized <= setting['maximum']:
            raise AlnorValidationError("Rounded flow is outside the setting limits")
        if setting['data_type'] == 0xF0:
            raw = struct.unpack('<I', struct.pack('<f', normalized))[0]
        else:
            raw = int(round(normalized * 10))
        await self.client.write_setting_by_tag(uid, tag, raw & 0xFFFF, raw >> 16)
        confirmed = await self.read_flow_setting(uid, tag)
        if abs(confirmed['value'] - normalized) > 0.01:
            raise AlnorSettingVerificationError("Flow setting readback mismatch")
        return float(confirmed['value'])

    async def write_percent_setting(self, unit_id: int, tag: int, value: float) -> float:
        """Write and verify a supported 0.5-percent generic setting."""
        if tag not in (BOOST_SUPPLY_TAG, BOOST_EXHAUST_TAG) or not 0 <= float(value) <= 100:
            raise AlnorValidationError("Invalid percentage setting")
        normalized = round(float(value) / GENERIC_PERCENT_RESOLUTION) * GENERIC_PERCENT_RESOLUTION
        normalized = round(normalized, 1)
        raw_value = int(round(normalized / GENERIC_PERCENT_RESOLUTION))

        await self.client.write_setting_by_tag(unit_id, tag, raw_value, 0)
        confirmed: float | None = None
        for delay in (0.0, 0.3, 0.7, 1.5):
            if delay:
                await asyncio.sleep(delay)
            words = await self.client.read_setting_by_tag(
                unit_id,
                tag,
                expected_data_type=GENERIC_PERCENT_DATA_TYPE,
                response_timeout=20.0,
            )
            try:
                decoded = _decode_generic_percent_setting(words)
            except AlnorModbusError as err:
                raise AlnorSettingVerificationError(str(err)) from err
            confirmed = float(decoded["value"])
            if abs(confirmed - normalized) <= 0.01:
                return confirmed
        raise AlnorSettingVerificationError(
            f"Setting tag {tag} readback mismatch: requested {normalized}, "
            f"received {confirmed}"
        )


    async def read_percent_setting(self, uid: int, tag: int) -> float:
        words = await self.client.read_setting_by_tag(
            uid, tag, expected_data_type=GENERIC_PERCENT_DATA_TYPE, response_timeout=20.0)
        value = float(_decode_generic_percent_setting(words)['value'])
        if not 0.0 <= value <= 100.0:
            raise AlnorProtocolError(f'Boost setting tag {tag} returned out-of-range value {value}')
        return value
