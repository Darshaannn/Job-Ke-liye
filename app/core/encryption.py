import base64
from abc import ABC, abstractmethod

from cryptography.fernet import Fernet, InvalidToken


class SecureStorageUnavailableError(RuntimeError):
    """Raised when OS keyring or encryption key is unavailable (fail closed)."""


class KeyringAdapter(ABC):
    """Abstract interface for OS-backed key storage."""

    @abstractmethod
    def get_key(self, service: str, username: str) -> str | None: ...

    @abstractmethod
    def set_key(self, service: str, username: str, key: str) -> None: ...


class OSKeyringAdapter(KeyringAdapter):
    """Production adapter backed by the OS keyring (Windows Credential Locker)."""

    def get_key(self, service: str, username: str) -> str | None:
        try:
            import keyring

            return keyring.get_password(service, username)
        except Exception as exc:
            raise SecureStorageUnavailableError("OS keyring unavailable") from exc

    def set_key(self, service: str, username: str, key: str) -> None:
        try:
            import keyring

            keyring.set_password(service, username, key)
        except Exception as exc:
            raise SecureStorageUnavailableError("OS keyring unavailable") from exc


class EncryptionService:
    """Authenticated encryption (Fernet/AES-128-CBC+HMAC) for sensitive payloads."""

    SERVICE_NAME = "careerpilot_local"
    KEY_ACCOUNT = "master_data_key"

    def __init__(self, keyring_adapter: KeyringAdapter, auto_provision: bool = False) -> None:
        self._keyring = keyring_adapter
        raw_key = self._keyring.get_key(self.SERVICE_NAME, self.KEY_ACCOUNT)
        if raw_key is None:
            if not auto_provision:
                raise SecureStorageUnavailableError(
                    "Master encryption key missing from secure storage; failing closed."
                )
            raw_key = Fernet.generate_key().decode("ascii")
            self._keyring.set_key(self.SERVICE_NAME, self.KEY_ACCOUNT, raw_key)
        try:
            # Validate key format
            decoded = base64.urlsafe_b64decode(raw_key.encode("ascii"))
            if len(decoded) != 32:
                raise ValueError("Invalid Fernet key length")
            self._fernet = Fernet(raw_key.encode("ascii"))
        except Exception as exc:
            raise SecureStorageUnavailableError("Invalid encryption key in secure storage") from exc

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt(self, ciphertext: str) -> str:
        try:
            return self._fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8")
        except InvalidToken as exc:
            raise SecureStorageUnavailableError("Decryption failed: invalid token or key") from exc
