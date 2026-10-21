"""Constants for the Alnor integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "alnor_brdg_discovery"
INTEGRATION_NAME: Final = "Alnor"
DEFAULT_PORT: Final = 502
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
MIN_BRDG_FIRMWARE_VERSION: Final = 0
MAX_BRDG_FIRMWARE_VERSION: Final = 255

BRDG_PRODUCT_ID: Final = 0x0001C848
BRDG_UNIT_ID: Final = 1
BRDG_FIRMWARE_REGISTER: Final = 40004
RF_UNIQUE_ADDRESS_REGISTER: Final = 40000
PRODUCT_REGISTER: Final = 40002

REG_BIND_PRODUCT: Final = 43000
REG_BIND_ACTION: Final = 43004
REG_BINDING_STATUS: Final = 43900
REG_BOUND_COUNT: Final = 43901
REG_BOUND_UIDS: Final = 43902

# Generic settings mailbox used by RF nodes. A setting is selected by its
# stable tag; the value and metadata are then exposed through the 409xx block.
REG_SETTING_READ_VALUE: Final = 40901
REG_SETTING_READ_TAG: Final = 40911
REG_SETTING_WRITE_TAG: Final = 40949
REG_SETTING_WRITE_VALUE: Final = 40951
REG_SETTING_WRITE_STATUS: Final = 40954
GENERIC_PERCENT_DATA_TYPE: Final = 0x0F
GENERIC_PERCENT_RESOLUTION: Final = 0.5
BOOST_SUPPLY_TAG: Final = 149
BOOST_EXHAUST_TAG: Final = 150

BIND_ABORT: Final = 200

PRODUCT_VMD_02RPS66: Final = 0x0001C88E
PRODUCT_VMD_02RPS66_2: Final = 0x0001C8A0
PRODUCT_VMI_02MC02: Final = 0x0001C86C
PRODUCT_VMI_02MPH04: Final = 0x0001C86A
PRODUCT_VMS_02C05: Final = 0x0001C845
PRODUCT_VMS_02HB04: Final = 0x0001C846
PRODUCT_ZONING_BOARD: Final = 0x0001C89C

# Binding command values are the low byte written to register 43004.
# 1 = incoming by product type, 3 = outgoing by product type.
#
# VMI-02MPH04 is intentionally not offered yet. The BRDG can bind it, but the
# current integration does not have a verified live-data register map for that
# model. Offering it would create a paired device without usable entities.
BINDING_PRODUCTS: Final = {
    "VMD-02RPS66": {"product_id": PRODUCT_VMD_02RPS66, "binding_type": 3},
    "VMD-02RPS66-2": {"product_id": PRODUCT_VMD_02RPS66_2, "binding_type": 3},
    "VMI-02MC02": {"product_id": PRODUCT_VMI_02MC02, "binding_type": 1},
    "VMS-02C05": {"product_id": PRODUCT_VMS_02C05, "binding_type": 1},
    "VMS-02HB04": {"product_id": PRODUCT_VMS_02HB04, "binding_type": 1},
    # Zoning board initiates binding, so BRDG uses incoming/listening mode.
    "ZONING-BOARD": {"product_id": PRODUCT_ZONING_BOARD, "binding_type": 1},
}

SUPPORTED_PRODUCTS: Final = {
    PRODUCT_VMD_02RPS66: "VMD-02RPS66",
    PRODUCT_VMD_02RPS66_2: "VMD-02RPS66-2",
    PRODUCT_VMI_02MC02: "VMI-02MC02",
    PRODUCT_VMS_02C05: "VMS-02C05",
    PRODUCT_VMS_02HB04: "VMS-02HB04",
    PRODUCT_ZONING_BOARD: "ZONING-BOARD",
}

VMD_PRODUCTS: Final = {PRODUCT_VMD_02RPS66, PRODUCT_VMD_02RPS66_2}
VMI_CO2_SENSOR_PRODUCTS: Final = {PRODUCT_VMI_02MC02}
VMS_CO2_SENSOR_PRODUCTS: Final = {PRODUCT_VMS_02C05}
CO2_SENSOR_PRODUCTS: Final = VMI_CO2_SENSOR_PRODUCTS | VMS_CO2_SENSOR_PRODUCTS
HUMIDITY_SENSOR_PRODUCTS: Final = {PRODUCT_VMS_02HB04}
ZONING_PRODUCTS: Final = {PRODUCT_ZONING_BOARD}

# Reserved/invalid 32-bit RF addresses must never become registry identities.
INVALID_RF_ADDRESSES: Final = {0x00000000, 0xFFFFFFFF}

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

REGISTRY_CLEANUP_VERSION: Final = 2
CONFIG_ENTRY_VERSION: Final = 4

ISSUE_GATEWAY_UNREACHABLE_PREFIX: Final = "gateway_unreachable"
ISSUE_INVALID_RF_PREFIX: Final = "invalid_rf_identity"

ZEROCONF_SERVICE_TYPE: Final = "_alnor-brdg._tcp.local."

PLATFORMS: Final = ["fan", "sensor", "binary_sensor", "select", "number", "button", "update"]
