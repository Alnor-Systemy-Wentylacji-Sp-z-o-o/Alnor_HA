"""Fetch and identify the latest Alnor BRDG firmware release."""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import unquote, urljoin, urlparse

from aiohttp import ClientError

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import MAX_BRDG_FIRMWARE_VERSION, MIN_BRDG_FIRMWARE_VERSION

MAX_SOURCE_BYTES = 256 * 1024
REQUEST_TIMEOUT_SECONDS = 10

# The production firmware filename is expected to look like:
# brdg_02em23_v53.bin
_FIRMWARE_FILENAME_RE = re.compile(
    r"(?P<filename>brdg[_-]02em23[_-]v(?P<version>\d{1,3})\.bin)",
    re.IGNORECASE,
)
_HREF_RE = re.compile(
    r"href\s*=\s*[\"'](?P<href>[^\"']*brdg[_-]02em23[_-]v(?P<version>\d{1,3})\.bin(?:\?[^\"']*)?)[\"']",
    re.IGNORECASE,
)


class FirmwareManifestError(Exception):
    """Raised when the firmware release source cannot be fetched or parsed."""


@dataclass(frozen=True, slots=True)
class FirmwareRelease:
    """Latest firmware information published by Alnor."""

    latest_version: int
    release_url: str | None = None
    release_summary: str | None = None
    published_at: str | None = None


BUILTIN_BRDG_RELEASE = FirmwareRelease(
    latest_version=53,
    release_url="http://su-cloud-production-fw.storage.googleapis.com/0001c848/53/firmware.bin",
    release_summary="Firmware 53 dla BRDG-02EM23. Aktualizacja przez Ethernet. Bramka pobierze firmware i uruchomi się ponownie.",
)

# Remote Access rev. 22, p. 60: self-update uses a folder URL; the gateway
# appends its hardware-specific filename. Keep the binary link for HA release
# information, but do not pass that full filename to register 46001.
BUILTIN_BRDG_DOWNLOAD_URL = "http://su-cloud-production-fw.storage.googleapis.com/0001c848/53"


def validate_manifest_url(value: str | None) -> str:
    """Return a normalized HTTP(S) firmware source URL or an empty string."""
    url = str(value or "").strip()
    if not url:
        return ""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Firmware source URL must use HTTP or HTTPS")
    return url


def _validate_version(version: int) -> int:
    """Validate the one-byte BRDG firmware version."""
    if not MIN_BRDG_FIRMWARE_VERSION <= version <= MAX_BRDG_FIRMWARE_VERSION:
        raise FirmwareManifestError("Firmware version must be in range 0-255")
    return version


def _release_from_filename(value: str, *, base_url: str | None = None) -> FirmwareRelease | None:
    """Extract a firmware version from a BRDG binary filename or URL."""
    decoded = unquote(value)
    parsed = urlparse(decoded)
    if (parsed.scheme in {"http", "https"}
            and parsed.netloc == "su-cloud-production-fw.storage.googleapis.com"):
        production = re.fullmatch(r"/0001c848/(\d{1,3})/firmware\.bin", parsed.path)
        if production:
            return FirmwareRelease(
                latest_version=_validate_version(int(production.group(1))),
                release_url=value,
            )
    match = _FIRMWARE_FILENAME_RE.search(decoded)
    if match is None:
        return None
    version = _validate_version(int(match.group("version")))
    release_url = urljoin(base_url, value) if base_url else value
    return FirmwareRelease(latest_version=version, release_url=release_url)


def _release_from_headers(final_url: str, content_disposition: str | None) -> FirmwareRelease | None:
    """Extract a release from the resolved URL or Content-Disposition header."""
    release = _release_from_filename(final_url)
    if release is not None:
        return release
    if content_disposition:
        release = _release_from_filename(content_disposition, base_url=final_url)
        if release is not None:
            return FirmwareRelease(
                latest_version=release.latest_version,
                release_url=final_url,
            )
    return None


def _release_mapping(payload: Any) -> dict[str, Any]:
    """Find the BRDG-02EM23 release object in supported JSON layouts."""
    if not isinstance(payload, dict):
        raise FirmwareManifestError("Firmware manifest root must be a JSON object")
    if "latest_version" in payload or "version" in payload or "filename" in payload:
        return payload
    for key in ("BRDG-02EM23", "brdg-02em23", "0x0001C848", "0001C848"):
        candidate = payload.get(key)
        if isinstance(candidate, dict):
            return candidate
    products = payload.get("products")
    if isinstance(products, dict):
        for key in ("BRDG-02EM23", "brdg-02em23", "0x0001C848", "0001C848"):
            candidate = products.get(key)
            if isinstance(candidate, dict):
                return candidate
    raise FirmwareManifestError("Manifest has no BRDG-02EM23 release entry")


def _parse_json_release(payload: Any, source_url: str | None = None) -> FirmwareRelease:
    """Parse one supported JSON release entry."""
    release = _release_mapping(payload)

    raw_version = release.get("latest_version", release.get("version"))
    if raw_version is None:
        filename = release.get("filename") or release.get("file") or release.get("url")
        if filename:
            filename_release = _release_from_filename(str(filename), base_url=source_url)
            if filename_release is not None:
                raw_version = filename_release.latest_version

    try:
        version = _validate_version(int(raw_version))
    except (TypeError, ValueError) as err:
        raise FirmwareManifestError(
            "Manifest firmware version is not an integer and no valid BRDG binary filename was found"
        ) from err

    release_url = release.get("release_url") or release.get("url") or release.get("filename")
    if release_url is not None:
        release_url = str(release_url).strip() or None
        if release_url and source_url:
            release_url = urljoin(source_url, release_url)
        if release_url:
            parsed = urlparse(release_url)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                release_url = None

    release_summary = release.get("release_summary") or release.get("release_notes")
    if release_summary is not None:
        release_summary = str(release_summary).strip() or None
        if release_summary and len(release_summary) > 4096:
            release_summary = release_summary[:4096]

    published_at = release.get("published_at") or release.get("release_date")
    if published_at is not None:
        published_at = str(published_at).strip() or None

    return FirmwareRelease(version, release_url, release_summary, published_at)


def _parse_directory_listing(text: str, source_url: str) -> FirmwareRelease:
    """Find the highest BRDG firmware version in an HTML/text directory listing."""
    candidates: list[tuple[int, str]] = []

    for match in _HREF_RE.finditer(text):
        version = int(match.group("version"))
        if MIN_BRDG_FIRMWARE_VERSION <= version <= MAX_BRDG_FIRMWARE_VERSION:
            candidates.append((version, urljoin(source_url, match.group("href"))))

    if not candidates:
        for match in _FIRMWARE_FILENAME_RE.finditer(text):
            version = int(match.group("version"))
            if MIN_BRDG_FIRMWARE_VERSION <= version <= MAX_BRDG_FIRMWARE_VERSION:
                candidates.append((version, urljoin(source_url, match.group("filename"))))

    if not candidates:
        raise FirmwareManifestError(
            "No file matching brdg_02em23_vNN.bin was found in the firmware source"
        )

    version, release_url = max(candidates, key=lambda item: item[0])
    return FirmwareRelease(latest_version=version, release_url=release_url)


def parse_firmware_manifest(text: str, source_url: str | None = None) -> FirmwareRelease:
    """Parse JSON, a plain number, or a directory page containing BRDG .bin files."""
    stripped = text.strip()
    if not stripped:
        raise FirmwareManifestError("Firmware source is empty")

    if stripped.isdigit():
        return FirmwareRelease(latest_version=_validate_version(int(stripped)))

    try:
        payload = json.loads(stripped)
    except json.JSONDecodeError:
        if source_url:
            return _parse_directory_listing(stripped, source_url)
        raise FirmwareManifestError("Firmware source is not valid JSON or a directory listing")

    return _parse_json_release(payload, source_url)


async def async_fetch_firmware_manifest(hass: HomeAssistant, url: str) -> FirmwareRelease:
    """Resolve a direct .bin URL, redirect, JSON/text source, or directory listing.

    The binary body is never downloaded. When the source resolves directly to a
    file such as ``brdg_02em23_v53.bin``, the version is read from the filename.
    For a directory listing, the highest matching version is selected.
    """
    normalized_url = validate_manifest_url(url)
    if not normalized_url:
        raise FirmwareManifestError("Firmware source URL is not configured")

    session = async_get_clientsession(hass)

    # HEAD is cheap and lets a stable URL redirect to a versioned .bin file.
    try:
        async with asyncio.timeout(REQUEST_TIMEOUT_SECONDS):
            async with session.head(normalized_url, allow_redirects=True) as response:
                if response.status < 400:
                    release = _release_from_headers(
                        str(response.url), response.headers.get("Content-Disposition")
                    )
                    if release is not None:
                        return release
                # HEAD is only an optimization. Any non-success response falls
                # through to GET because some file servers block HEAD requests.
    except (ClientError, TimeoutError, OSError):
        # Some simple file servers do not support HEAD. Continue with GET.
        pass

    try:
        async with asyncio.timeout(REQUEST_TIMEOUT_SECONDS):
            async with session.get(
                normalized_url,
                allow_redirects=True,
                headers={
                    "Accept": "application/json, text/plain, text/html;q=0.9, application/octet-stream;q=0.8"
                },
            ) as response:
                if response.status != 200:
                    raise FirmwareManifestError(
                        f"Firmware source returned HTTP {response.status}"
                    )

                final_url = str(response.url)
                release = _release_from_headers(
                    final_url, response.headers.get("Content-Disposition")
                )
                if release is not None:
                    # Do not read/download the firmware binary itself.
                    return release

                if response.content_length is not None and response.content_length > MAX_SOURCE_BYTES:
                    raise FirmwareManifestError(
                        "Firmware source is too large and does not resolve to a versioned BRDG .bin file"
                    )

                body = await response.content.read(MAX_SOURCE_BYTES + 1)
                charset = response.charset or "utf-8"
    except FirmwareManifestError:
        raise
    except (ClientError, TimeoutError, OSError) as err:
        raise FirmwareManifestError(f"Could not download firmware source: {err}") from err

    if len(body) > MAX_SOURCE_BYTES:
        raise FirmwareManifestError("Firmware source is too large")

    try:
        text = body.decode(charset)
    except (LookupError, UnicodeDecodeError) as err:
        raise FirmwareManifestError(
            "The URL returned binary data, but its filename does not match brdg_02em23_vNN.bin"
        ) from err

    return parse_firmware_manifest(text, final_url)
