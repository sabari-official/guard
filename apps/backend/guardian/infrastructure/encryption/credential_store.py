"""Windows Credential Manager adapter + isolated in-memory test store."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import sys
from typing import Protocol

from guardian.core.exceptions import PermissionDeniedError

_CRED_TYPE_GENERIC = 1
_CRED_PERSIST_LOCAL_MACHINE = 2
_TARGET_PREFIX = "GuardianAI/provider/"


class SecretStore(Protocol):
    """Abstract interface for storing free-tier provider credentials off disk."""

    def get_secret(self, provider: str) -> str | None: ...

    def set_secret(self, provider: str, secret_value: str) -> None: ...

    def delete_secret(self, provider: str) -> bool: ...

    def has_secret(self, provider: str) -> bool: ...


class InMemorySecretStore:
    """Ephemeral memory-only store for isolated automated test runs."""

    def __init__(self) -> None:
        self._items: dict[str, str] = {}

    def get_secret(self, provider: str) -> str | None:
        return self._items.get(provider)

    def set_secret(self, provider: str, secret_value: str) -> None:
        cleaned = secret_value.strip()
        if not cleaned:
            raise ValueError("Secret value cannot be empty.")
        self._items[provider] = cleaned

    def delete_secret(self, provider: str) -> bool:
        return self._items.pop(provider, None) is not None

    def has_secret(self, provider: str) -> bool:
        return provider in self._items


class _CredentialStruct(ctypes.Structure):
    _fields_ = [
        ("Flags", wt.DWORD),
        ("Type", wt.DWORD),
        ("TargetName", wt.LPWSTR),
        ("Comment", wt.LPWSTR),
        ("LastWritten", wt.FILETIME),
        ("CredentialBlobSize", wt.DWORD),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_byte)),
        ("Persist", wt.DWORD),
        ("AttributeCount", wt.DWORD),
        ("Attributes", ctypes.c_void_p),
        ("TargetAlias", wt.LPWSTR),
        ("UserName", wt.LPWSTR),
    ]


class WindowsCredentialManagerStore:
    """Store provider API keys natively in Windows Credential Manager via advapi32."""

    def __init__(self) -> None:
        if sys.platform != "win32":
            raise PermissionDeniedError(
                "Windows Credential Manager store is only available on Windows hosts.",
            )
        self._advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)

    @staticmethod
    def _target(provider: str) -> str:
        return f"{_TARGET_PREFIX}{provider}"

    def get_secret(self, provider: str) -> str | None:
        pcred = ctypes.POINTER(_CredentialStruct)()
        ok = self._advapi32.CredReadW(
            self._target(provider),
            _CRED_TYPE_GENERIC,
            0,
            ctypes.byref(pcred),
        )
        if not ok:
            return None
        try:
            cred = pcred.contents
            size = int(cred.CredentialBlobSize)
            if size <= 0 or not cred.CredentialBlob:
                return None
            raw = ctypes.string_at(cred.CredentialBlob, size)
            return raw.decode("utf-16-le")
        finally:
            self._advapi32.CredFree(pcred)

    def set_secret(self, provider: str, secret_value: str) -> None:
        cleaned = secret_value.strip()
        if not cleaned:
            raise ValueError("API key cannot be blank.")
        encoded = cleaned.encode("utf-16-le")
        blob = (ctypes.c_byte * len(encoded)).from_buffer_copy(encoded)
        cred = _CredentialStruct(
            Flags=0,
            Type=_CRED_TYPE_GENERIC,
            TargetName=self._target(provider),
            Comment="Guardian AI Free-Only Provider Key",
            CredentialBlobSize=len(encoded),
            CredentialBlob=blob,
            Persist=_CRED_PERSIST_LOCAL_MACHINE,
            AttributeCount=0,
            Attributes=None,
            TargetAlias=None,
            UserName="guardian-ai",
        )
        ok = self._advapi32.CredWriteW(ctypes.byref(cred), 0)
        if not ok:
            err = ctypes.get_last_error()
            raise PermissionDeniedError(
                f"Failed to persist credential in Windows Credential Manager (win32 error {err}).",
            )

    def delete_secret(self, provider: str) -> bool:
        ok = self._advapi32.CredDeleteW(self._target(provider), _CRED_TYPE_GENERIC, 0)
        return bool(ok)

    def has_secret(self, provider: str) -> bool:
        return self.get_secret(provider) is not None
