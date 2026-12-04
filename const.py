"""Constants for the Alnor integration."""

from __future__ import annotations

from typing import Final

# Compatibility exports: protocol definitions live only in pyalnor.
from .pyalnor.const import (
    BINDING_PRODUCTS,
    BIND_ABORT,
    BOOST_EXHAUST_TAG,
    BOOST_SUPPLY_TAG,
    BRDG_FIRMWARE_REGISTER,
    BRDG_PRODUCT_ID,
    BRDG_UNIT_ID,
    CO2_SENSOR_PRODUCTS,
    DEFAULT_PORT,
    GENERIC_PERCENT_DATA_TYPE,
    GENERIC_PERCENT_RESOLUTION,
    HUMIDITY_SENSOR_PRODUCTS,
    INVALID_RF_ADDRESSES,
    MAX_BRDG_FIRMWARE_VERSION,
    MIN_BRDG_FIRMWARE_VERSION,
    PRODUCT_REGISTER,
    PRODUCT_VMD_02RPS66,
    PRODUCT_VMD_02RPS66_2,
    PRODUCT_VMI_02MC02,
    PRODUCT_VMI_02MPH04,
    PRODUCT_VMS_02C05,
    PRODUCT_VMS_02HB04,
    REG_BINDING_STATUS,
    REG_BIND_ACTION,
    REG_BIND_PRODUCT,
    REG_BOUND_COUNT,
    REG_BOUND_UIDS,
    REG_SETTING_READ_TAG,
    REG_SETTING_READ_VALUE,
    REG_SETTING_WRITE_STATUS,
    REG_SETTING_WRITE_TAG,
    REG_SETTING_WRITE_VALUE,
    RF_UNIQUE_ADDRESS_REGISTER,
    VMD_PRODUCTS,
    VMI_CO2_SENSOR_PRODUCTS,
    VMS_CO2_SENSOR_PRODUCTS,
)

DOMAIN: Final = "alnor_brdg_discovery"
INTEGRATION_NAME: Final = "Alnor"

DEFAULT_SCAN_INTERVAL: Final = 30
MIN_SCAN_INTERVAL: Final = 10
MAX_SCAN_INTERVAL: Final = 300

# The coordinator attempts to recover a DHCP address after this many
# consecutive polling failures. Recovery is rate-limited to protect the LAN.
DEFAULT_RECOVERY_FAILURE_THRESHOLD: Final = 3
DEFAULT_RECOVERY_COOLDOWN_SECONDS: Final = 60
MIN_RECOVERY_FAILURE_THRESHOLD: Final = 1
MAX_RECOVERY_FAILURE_THRESHOLD: Final = 10
MIN_RECOVERY_COOLDOWN_SECONDS: Final = 30
MAX_RECOVERY_COOLDOWN_SECONDS: Final = 600

# User-facing model names belong to the Home Assistant adapter.
SUPPORTED_PRODUCTS: Final = {
    PRODUCT_VMD_02RPS66: "Rekuperator prod. do 2022",
    PRODUCT_VMD_02RPS66_2: "Rekuperator",
    PRODUCT_VMI_02MC02: "HRQ-SENS-I-CO2",
    PRODUCT_VMS_02C05: "HRQ-SENS-CO2",
    PRODUCT_VMS_02HB04: "HRQ-SENS-RH",
}


DEFAULT_BINDING_MODEL: Final = "VMD-02RPS66-2"
DEFAULT_BINDING_UID: Final = 7

CONF_BINDING_MODEL: Final = "binding_model"
CONF_BINDING_UID: Final = "binding_uid"
CONF_MAC: Final = "mac"
CONF_RF_UID_MAP: Final = "rf_uid_map"
CONF_IGNORED_RF_DEVICES: Final = "ignored_rf_devices"
CONF_BOOST_SETTING_CACHE: Final = "boost_setting_cache"
CONF_REGISTRY_CLEANUP_VERSION: Final = "registry_cleanup_version"
CONF_SCAN_INTERVAL: Final = "scan_interval"
CONF_RECOVERY_FAILURE_THRESHOLD: Final = "recovery_failure_threshold"
CONF_RECOVERY_COOLDOWN_SECONDS: Final = "recovery_cooldown_seconds"
CONF_LATEST_BRDG_FIRMWARE_VERSION: Final = "latest_brdg_firmware_version"  # legacy fallback
CONF_FIRMWARE_MANIFEST_URL: Final = "firmware_manifest_url"
CONF_FIRMWARE_MANIFEST_CACHE: Final = "firmware_manifest_cache"
FIRMWARE_MANIFEST_REFRESH_SECONDS: Final = 6 * 60 * 60
FIRMWARE_MANIFEST_RETRY_SECONDS: Final = 15 * 60
VMD_SETTINGS_REFRESH_SECONDS: Final = 5 * 60
VMD_SETTINGS_RETRY_SECONDS: Final = 30

REGISTRY_CLEANUP_VERSION: Final = 2
CONFIG_ENTRY_VERSION: Final = 4

ISSUE_GATEWAY_UNREACHABLE_PREFIX: Final = "gateway_unreachable"
ISSUE_INVALID_RF_PREFIX: Final = "invalid_rf_identity"

ZEROCONF_SERVICE_TYPE: Final = "_alnor-brdg._tcp.local."

PLATFORMS: Final = ["fan", "sensor", "binary_sensor", "select", "number", "button", "update"]
