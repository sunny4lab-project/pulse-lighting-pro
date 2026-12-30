"""Per-user secret storage for the trusted-workstation token (never a password).

Backends, in order:
- macOS: the login Keychain, through /usr/bin/security (generic password, this app's service);
- Windows: DPAPI (CryptProtectData), so the file can only be decrypted by this Windows user;
- otherwise: a file readable only by this OS user (mode 0600) in the settings folder.

The stored value is a random token. The operator database keeps only its SHA-256 hash, so a copy
of the database alone cannot restore a session, and a stolen token is revoked by Lock console,
Switch operator or Forget this workstation.
"""
import base64
import hashlib
import os
import subprocess
import sys
from pathlib import Path

SERVICE = "Pulse Lighting Pro trusted workstation"


def service_of(folder):
    """The Keychain's name for the token. The Keychain is one for the whole Mac, but a trial version has a settings folder of its own: with one
    name for both, signing in or locking in the trial would sign out the installed console. That one keeps the name it always had."""
    usual = Path.home() / ".config" / "PulseLightingPro" / "secrets"
    folder = Path(os.path.abspath(folder))
    return SERVICE if folder == usual else f"{SERVICE} ({hashlib.sha256(str(folder).encode()).hexdigest()[:10]})"


class SecretStore:
    def __init__(self, folder, *, platform=None, runner=subprocess.run):
        self.folder = Path(folder)
        self.platform = platform or sys.platform
        self.runner = runner
        self.service = service_of(self.folder)

    @property
    def backend(self):
        if self.platform == "darwin" and Path("/usr/bin/security").exists():
            return "macOS Keychain"
        if self.platform == "win32":
            return "Windows DPAPI"
        return "user-only file"

    def _file(self, account):
        safe = "".join(c for c in account if c.isalnum() or c in "-_") or "token"
        return self.folder / f"{safe}.secret"

    # close_fds=False: macOS then starts the helper without copying the program's memory map (fork), which held up the DMX output.
    def save(self, account, secret: bytes):
        encoded = base64.b64encode(secret).decode("ascii")
        backend = self.backend
        if backend == "macOS Keychain":
            result = self.runner(["/usr/bin/security", "add-generic-password", "-U", "-a", account, "-s", self.service,
                                  "-w", encoded], capture_output=True, text=True, timeout=10, close_fds=False)
            if result.returncode == 0:
                return backend
        data = _dpapi(secret, protect=True) if backend == "Windows DPAPI" else secret
        path = self._file(account)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        return backend if backend == "Windows DPAPI" else "user-only file"

    def load(self, account):
        if self.backend == "macOS Keychain":
            try:
                result = self.runner(["/usr/bin/security", "find-generic-password", "-a", account, "-s", self.service,
                                      "-w"], capture_output=True, text=True, timeout=10, close_fds=False)
            except (OSError, subprocess.SubprocessError):
                result = None
            if result is not None and result.returncode == 0:
                try:
                    return base64.b64decode(result.stdout.strip())
                except ValueError:
                    return None
        path = self._file(account)
        try:
            if os.name != "nt" and path.stat().st_mode & 0o077:
                return None                    # readable by others: do not trust it
            data = path.read_bytes()
        except OSError:
            return None
        if self.backend == "Windows DPAPI":
            try:
                return _dpapi(data, protect=False)
            except OSError:
                return None
        return data

    def delete(self, account):
        if self.backend == "macOS Keychain":
            try:
                self.runner(["/usr/bin/security", "delete-generic-password", "-a", account, "-s", self.service],
                            capture_output=True, text=True, timeout=10, close_fds=False)
            except (OSError, subprocess.SubprocessError):
                pass
        try:
            self._file(account).unlink()
        except OSError:
            pass


def _dpapi(data, *, protect):
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    source = ctypes.create_string_buffer(data, len(data))
    blob_in = Blob(len(data), ctypes.cast(source, ctypes.POINTER(ctypes.c_char)))
    blob_out = Blob()
    crypt = ctypes.windll.crypt32
    call = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    if not call(ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)):
        raise OSError("DPAPI refused the data")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)
