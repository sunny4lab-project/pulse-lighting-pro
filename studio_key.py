"""The key of the operator's Claude account, in the operating system's own store and nowhere else (Phase 6).

macOS: the login Keychain. Windows: Credential Manager. Linux: the desktop's Secret Service, when ``secret-tool`` is there.
Where there is no such store, the key is kept only until the window closes; it is never written to a file. On a Mac it goes to
the Keychain tool through a pipe, because the words of a command can be read by other programs while it runs.
"""
import base64
import os
import shutil
import subprocess
import sys

SERVICE, ACCOUNT = "Pulse Stage Studio", "Claude"
OLD_ACCOUNT = "stage-studio-claude"                       # where the first trial versions kept it


class KeyStore:
    def __init__(self, platform=None, runner=subprocess.run, keychain=None):
        self.platform, self.runner, self.session = platform or sys.platform, runner, None
        if os.environ.get("PULSE_STUDIO_NO_KEY") and not keychain:
            self.platform = "none"                         # automatic tests: never the operator's own key, so never a real request
        self.keychain = [keychain] if keychain else []       # another Keychain file, for tests

    @property
    def place(self):
        """Where the key is kept, in words; None when only for this session."""
        if self.platform == "darwin":
            return "this Mac's Keychain"
        if self.platform == "win32":
            return "Windows Credential Manager"
        return "this computer's key ring" if self.platform != "none" and shutil.which("secret-tool") else None

    def _run(self, command, text=None):
        try:
            return self.runner(command, input=text, capture_output=True, text=True, timeout=10,
                               close_fds=False)               # macOS: no fork, which held up the DMX output
        except (OSError, subprocess.SubprocessError):
            return None

    def save(self, key):
        """True when the system keeps it; False when it lives only until the window closes."""
        key = key.strip()
        if not key or not key.isascii() or not key.isprintable() or any(c.isspace() for c in key) or len(key) > 400:
            raise ValueError("That does not look like a key. Copy it again from the page where you made it.")
        self.session = key
        coded = base64.b64encode(key.encode("ascii")).decode("ascii")
        if self.platform == "darwin":
            words = " ".join(["add-generic-password", "-U", "-a", f'"{ACCOUNT}"', "-s", f'"{SERVICE}"', "-w", coded, *(f'"{k}"' for k in self.keychain)])
            self._run(["/usr/bin/security", "-i"], words + "\n")
        elif self.platform == "win32":
            _windows_write(SERVICE, ACCOUNT, coded.encode("ascii"))
        elif self.place:
            self._run(["secret-tool", "store", "--label=" + SERVICE, "service", SERVICE, "account", ACCOUNT], coded)
        return self._stored() == key

    def _stored(self):
        if self.platform == "darwin":
            done = self._run(["/usr/bin/security", "find-generic-password", "-a", ACCOUNT, "-s", SERVICE, "-w", *self.keychain])
            coded = done.stdout.strip() if done is not None and done.returncode == 0 else ""
        elif self.platform == "win32":
            coded = (_windows_read(SERVICE) or b"").decode("ascii", "ignore")
        elif self.place:
            done = self._run(["secret-tool", "lookup", "service", SERVICE, "account", ACCOUNT])
            coded = done.stdout.strip() if done is not None and done.returncode == 0 else ""
        else:
            coded = ""
        try:
            return base64.b64decode(coded, validate=True).decode("ascii") if coded else ""
        except ValueError:
            return ""

    def load(self):
        if not self.session:
            self.session = self._stored() or self._moved() or None
        return self.session or ""

    def _moved(self):
        """A key saved by the first trial versions, moved to its own place."""
        if self.keychain or self.runner is not subprocess.run or self.platform == "none":
            return ""
        from operator_preferences import preferences_path
        from secret_store import SecretStore
        old = SecretStore(preferences_path().parent)
        found = old.load(OLD_ACCOUNT)
        if not found:
            return ""
        try:
            key = found.decode("ascii")
            if self.save(key):
                old.delete(OLD_ACCOUNT)
            return key
        except ValueError:
            return ""

    def delete(self):
        self.session = None
        if self.platform == "darwin":
            self._run(["/usr/bin/security", "delete-generic-password", "-a", ACCOUNT, "-s", SERVICE, *self.keychain])
        elif self.platform == "win32":
            _windows_delete(SERVICE)
        elif self.place:
            self._run(["secret-tool", "clear", "service", SERVICE, "account", ACCOUNT])


# ----- Windows Credential Manager ---------------------------------------------------------------------------------------

def _credential():
    import ctypes
    from ctypes import wintypes

    class Credential(ctypes.Structure):
        _fields_ = [("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR), ("Comment", wintypes.LPWSTR),
                    ("LastWritten", wintypes.FILETIME), ("CredentialBlobSize", wintypes.DWORD), ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
                    ("Persist", wintypes.DWORD), ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p),
                    ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR)]
    api = ctypes.WinDLL("advapi32", use_last_error=True)
    api.CredWriteW.argtypes, api.CredWriteW.restype = [ctypes.POINTER(Credential), wintypes.DWORD], wintypes.BOOL
    api.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(Credential))]
    api.CredReadW.restype = wintypes.BOOL
    api.CredDeleteW.argtypes, api.CredDeleteW.restype = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD], wintypes.BOOL
    api.CredFree.argtypes, api.CredFree.restype = [ctypes.c_void_p], None
    return ctypes, Credential, api


def _windows_write(target, user, data):
    ctypes, Credential, api = _credential()
    blob = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    item = Credential(Type=1, TargetName=target, UserName=user, CredentialBlobSize=len(data),
                      CredentialBlob=ctypes.cast(blob, ctypes.POINTER(ctypes.c_ubyte)), Persist=2)      # generic; this computer, this user
    return bool(api.CredWriteW(ctypes.byref(item), 0))


def _windows_read(target):
    ctypes, Credential, api = _credential()
    found = ctypes.POINTER(Credential)()
    if not api.CredReadW(target, 1, 0, ctypes.byref(found)):
        return None
    try:
        return ctypes.string_at(found.contents.CredentialBlob, found.contents.CredentialBlobSize)
    finally:
        api.CredFree(found)


def _windows_delete(target):
    _ctypes, _Credential, api = _credential()
    api.CredDeleteW(target, 1, 0)


__all__ = ["KeyStore", "SERVICE", "ACCOUNT"]
