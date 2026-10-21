"""Automatic local-network scanner for Alnor BRDG."""
from __future__ import annotations

import asyncio
import logging
import re
import socket
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Network, ip_address, ip_network
from pathlib import Path

from homeassistant.components import network
from homeassistant.components.dhcp.models import DATA_DHCP
from homeassistant.core import HomeAssistant

from .modbus_probe import probe_brdg

_LOGGER = logging.getLogger(__name__)

MAX_CONCURRENT_PORT_CHECKS = 96
PORT_CHECK_TIMEOUT = 0.35
VERIFY_TIMEOUT = 2.5
VERIFY_RETRIES = 3

# Prevent several configured BRDG entries from performing full /24 scans at
# exactly the same time after a router restart.
_SCAN_LOCK = asyncio.Lock()


@dataclass(frozen=True, slots=True)
class DiscoveredGateway:
    """A verified Alnor BRDG found on the local network."""

    host: str
    port: int
    mac: str

    @property
    def key(self) -> str:
        """Stable key used by config flow selections."""
        return self.mac.replace(":", "")

    @property
    def label(self) -> str:
        """Human-readable list label."""
        return f"BRDG-02EM23 — {self.host} — {self.mac.upper()}"


def normalize_mac(value: str | None) -> str | None:
    """Normalize a MAC address to lower-case colon notation."""
    if not value:
        return None
    raw = re.sub(r"[^0-9A-Fa-f]", "", value)
    if len(raw) != 12 or raw in {"000000000000", "ffffffffffff"}:
        return None
    return ":".join(raw[index : index + 2] for index in range(0, 12, 2)).lower()


def _is_usable_private_ipv4(value: str | None) -> bool:
    """Return True for a usable private IPv4 address."""
    if not value:
        return False
    try:
        addr = ip_address(value)
    except ValueError:
        return False
    return (
        isinstance(addr, IPv4Address)
        and addr.is_private
        and not addr.is_loopback
        and not addr.is_link_local
        and not addr.is_multicast
        and not addr.is_unspecified
    )


async def _networks_for_hass(hass: HomeAssistant) -> tuple[list[IPv4Network], set[str]]:
    """Return local IPv4 networks and HA's own addresses."""
    adapters = await network.async_get_adapters(hass)
    found: dict[str, IPv4Network] = {}
    own_addresses: set[str] = set()

    for adapter in adapters:
        if not adapter.get("enabled", False):
            continue
        for ip_info in adapter.get("ipv4", []):
            address = ip_info.get("address")
            prefix = ip_info.get("network_prefix")
            if not _is_usable_private_ipv4(address) or prefix is None:
                continue
            own_addresses.add(address)
            net = ip_network(f"{address}/{prefix}", strict=False)
            if not isinstance(net, IPv4Network) or not net.is_private:
                continue
            # Avoid accidentally scanning very large corporate/VPN networks.
            if net.prefixlen < 24:
                net = ip_network(f"{address}/24", strict=False)
            found[str(net)] = net

    if not found:
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                sock.connect(("192.0.2.1", 9))
                address = sock.getsockname()[0]
            finally:
                sock.close()
            if _is_usable_private_ipv4(address):
                own_addresses.add(address)
                net = ip_network(f"{address}/24", strict=False)
                found[str(net)] = net
        except OSError:
            pass

    return list(found.values()), own_addresses


async def _dhcp_candidates(hass: HomeAssistant) -> dict[str, str]:
    """Return IP-to-MAC mappings currently known by HA DHCP discovery.

    Home Assistant stores DHCP observations by normalized MAC in the DHCP
    component's address cache. There is no public ``async_discovered_*``
    iterator in HA 2026.7, so read the typed component data instead of calling
    a non-existent helper. The integration declares ``dhcp`` as a dependency,
    therefore this cache is normally available before Alnor setup starts.
    """
    candidates: dict[str, str] = {}
    dhcp_data = hass.data.get(DATA_DHCP)
    if dhcp_data is None:
        _LOGGER.debug("DHCP discovery cache is not available")
        return candidates

    for raw_mac, address_data in getattr(dhcp_data, "address_data", {}).items():
        host = address_data.get("ip")
        mac = normalize_mac(raw_mac)
        if _is_usable_private_ipv4(host) and mac:
            candidates[str(host)] = mac
    return candidates


def _read_arp_table() -> dict[str, str]:
    """Read the Linux IPv4 neighbour cache from /proc/net/arp."""
    result: dict[str, str] = {}
    try:
        lines = Path("/proc/net/arp").read_text(encoding="ascii").splitlines()[1:]
    except OSError:
        return result
    for line in lines:
        fields = line.split()
        if len(fields) < 4:
            continue
        host, _hw_type, flags, mac_raw = fields[:4]
        mac = normalize_mac(mac_raw)
        if flags != "0x0" and _is_usable_private_ipv4(host) and mac:
            result[host] = mac
    return result


async def _tcp_port_open(host: str, port: int) -> bool:
    """Quickly test whether a TCP port accepts a connection."""
    writer: asyncio.StreamWriter | None = None
    try:
        _reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port), timeout=PORT_CHECK_TIMEOUT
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


async def _verify_with_retries(host: str, port: int) -> bool:
    """Verify the BRDG product registers with a few retries."""
    for attempt in range(VERIFY_RETRIES):
        if await probe_brdg(host, port, timeout=VERIFY_TIMEOUT):
            return True
        if attempt + 1 < VERIFY_RETRIES:
            await asyncio.sleep(0.35 * (attempt + 1))
    return False


async def _scan_for_brdg_unlocked(
    hass: HomeAssistant, port: int = 502
) -> list[DiscoveredGateway]:
    """Scan for every verified BRDG; caller must hold _SCAN_LOCK."""
    networks, own_addresses = await _networks_for_hass(hass)
    dhcp_candidates = await _dhcp_candidates(hass)
    verified_hosts: set[str] = set()

    # Check DHCP-known clients first, but do not return early: there may be more
    # than one BRDG and not every router exposes all leases immediately.
    for host in sorted(set(dhcp_candidates) - own_addresses):
        if await _verify_with_retries(host, port):
            verified_hosts.add(host)

    all_hosts: set[str] = set()
    for net in networks:
        all_hosts.update(str(host) for host in net.hosts())
    all_hosts.difference_update(own_addresses)
    all_hosts.difference_update(verified_hosts)

    semaphore = asyncio.Semaphore(MAX_CONCURRENT_PORT_CHECKS)

    async def check_port(host: str) -> str | None:
        async with semaphore:
            return host if await _tcp_port_open(host, port) else None

    tasks = [asyncio.create_task(check_port(host)) for host in sorted(all_hosts)]
    open_hosts = [host for host in await asyncio.gather(*tasks) if host]
    if open_hosts:
        # Give the kernel neighbour cache a moment to record the TCP peers.
        await asyncio.sleep(0.25)

    for host in sorted(open_hosts, key=lambda value: ip_address(value)):
        if await _verify_with_retries(host, port):
            verified_hosts.add(host)

    # TCP/Modbus traffic above refreshes the kernel neighbour table.
    arp_candidates = await hass.async_add_executor_job(_read_arp_table)
    results: list[DiscoveredGateway] = []
    for host in sorted(verified_hosts, key=lambda value: ip_address(value)):
        mac = dhcp_candidates.get(host) or arp_candidates.get(host)
        if not mac:
            _LOGGER.warning(
                "Verified Alnor BRDG at %s but could not resolve its MAC address; "
                "it will not be offered for configuration",
                host,
            )
            continue
        results.append(DiscoveredGateway(host=host, port=port, mac=mac))

    # Deduplicate by MAC in case stale DHCP/ARP entries contain two IPs. A host
    # that actually answered Modbus wins; in normal operation there is one.
    by_mac: dict[str, DiscoveredGateway] = {}
    for gateway in results:
        by_mac[gateway.mac] = gateway

    _LOGGER.debug(
        "Alnor scan checked %s hosts, found %s BRDG devices with MAC identity",
        len(all_hosts) + len(dhcp_candidates),
        len(by_mac),
    )
    return sorted(by_mac.values(), key=lambda item: ip_address(item.host))


async def scan_for_brdg(
    hass: HomeAssistant, port: int = 502
) -> list[DiscoveredGateway]:
    """Find all verified Alnor BRDG devices on the local network."""
    async with _SCAN_LOCK:
        return await _scan_for_brdg_unlocked(hass, port)


async def find_brdg_by_mac(
    hass: HomeAssistant,
    mac: str,
    port: int = 502,
    preferred_host: str | None = None,
) -> DiscoveredGateway | None:
    """Find one configured BRDG by its persistent MAC identity.

    Fast paths use Home Assistant's DHCP cache and the Linux neighbour table.
    A full local /24 scan is only used when those caches do not contain the
    target MAC. This remains safe with any number of BRDG units because every
    candidate is matched against the exact stored MAC and then verified by
    its Modbus product registers.
    """
    target_mac = normalize_mac(mac)
    if target_mac is None:
        return None

    async with _SCAN_LOCK:
        dhcp_candidates = await _dhcp_candidates(hass)
        arp_candidates = await hass.async_add_executor_job(_read_arp_table)

        candidate_hosts: list[str] = []
        if preferred_host and _is_usable_private_ipv4(preferred_host):
            candidate_hosts.append(preferred_host)
        candidate_hosts.extend(
            host for host, candidate_mac in dhcp_candidates.items()
            if candidate_mac == target_mac
        )
        candidate_hosts.extend(
            host for host, candidate_mac in arp_candidates.items()
            if candidate_mac == target_mac
        )

        # Preserve order while removing duplicates.
        candidate_hosts = list(dict.fromkeys(candidate_hosts))
        for host in candidate_hosts:
            known_mac = dhcp_candidates.get(host) or arp_candidates.get(host)
            # If the preferred old IP now belongs to another device, do not
            # mistake it for this BRDG even if port 502 is open.
            if known_mac is not None and known_mac != target_mac:
                continue
            if not await _verify_with_retries(host, port):
                continue

            # A direct probe may have just populated ARP; confirm the MAC after
            # the connection before accepting a previously unknown host.
            if known_mac is None:
                refreshed_arp = await hass.async_add_executor_job(_read_arp_table)
                known_mac = refreshed_arp.get(host)
            if known_mac == target_mac:
                return DiscoveredGateway(host=host, port=port, mac=target_mac)

        # Cache lookup failed. Perform one serialized full scan and select only
        # the gateway whose MAC equals the config entry identity.
        gateways = await _scan_for_brdg_unlocked(hass, port)
        return next((gateway for gateway in gateways if gateway.mac == target_mac), None)

async def identify_brdg_at_host(
    hass: HomeAssistant,
    host: str,
    port: int = 502,
) -> DiscoveredGateway | None:
    """Verify one host and resolve its persistent MAC identity."""
    resolved_host = host
    if not _is_usable_private_ipv4(resolved_host):
        try:
            resolved_host = await hass.async_add_executor_job(
                socket.gethostbyname, host
            )
        except OSError:
            return None
    if not _is_usable_private_ipv4(resolved_host):
        return None
    if not await _verify_with_retries(resolved_host, port):
        return None

    dhcp_candidates = await _dhcp_candidates(hass)
    arp_candidates = await hass.async_add_executor_job(_read_arp_table)
    mac = dhcp_candidates.get(resolved_host) or arp_candidates.get(resolved_host)
    if mac is None:
        # The Modbus connection above normally refreshes ARP. Wait briefly for
        # the kernel neighbour table before giving up.
        await asyncio.sleep(0.25)
        arp_candidates = await hass.async_add_executor_job(_read_arp_table)
        mac = arp_candidates.get(resolved_host)
    if mac is None:
        return None
    return DiscoveredGateway(host=resolved_host, port=port, mac=mac)
