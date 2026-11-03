"""Stable exception hierarchy. Messages are diagnostic, not machine-readable API."""

class AlnorError(Exception):
    """Base class for failures reported by pyalnor."""

class AlnorValidationError(AlnorError, ValueError):
    """Invalid caller input; no operation should be retried without correction."""

class AlnorModbusError(AlnorError):
    """Modbus failure; retained as the compatibility base for transport errors."""

    def __init__(self, message: str, *, exception_code: int | None = None,
                 unit_id: int | None = None, function: int | None = None,
                 address: int | None = None, count: int | None = None) -> None:
        super().__init__(message)
        self.exception_code = exception_code
        self.unit_id = unit_id
        self.function = function
        self.address = address
        self.count = count

class AlnorConnectionError(AlnorModbusError):
    """Connection failed, timed out or ended before the complete response."""

class AlnorProtocolError(AlnorModbusError):
    """Malformed response or an explicit Modbus exception from the gateway."""

class AlnorSettingVerificationError(AlnorModbusError):
    """A transmitted setting could not be confirmed; do not blindly repeat it."""

class FirmwareManifestError(AlnorError):
    """The firmware release source could not be fetched or parsed."""

class FirmwareUpdateError(AlnorError, ValueError):
    """Firmware precondition or verification failed (ValueError compatibility)."""

class FirmwareUpdateTimeout(FirmwareUpdateError):
    """The target version was not confirmed within the deadline.

    A timeout does not prove installation failed. Check the version before retrying.
    """

    def __init__(self, message: str, *, target_version: int,
                 last_download_status: int | None = None) -> None:
        super().__init__(message)
        self.target_version = target_version
        self.last_download_status = last_download_status
