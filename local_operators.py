"""Offline operator identities and a fail-closed privileged command policy."""
import hashlib
from contextlib import contextmanager
import hmac
import os
from pathlib import Path
import secrets
import sqlite3
import time


ROLE_PERMISSIONS={
    "Administrator":{"users","hardware","patch","record","play","training","blackout"},
    "Lighting Engineer":{"hardware","patch","record","play","training","blackout"},
    "Operator":{"play","training","blackout"},
    "Trainee":{"training"},
}


class LocalOperators:
    def __init__(self,path,*,clock=time.monotonic,timeout=900):
        self.path=Path(path)
        self.clock=clock
        self.timeout=timeout
        self.session=None
        self.retry_at=0

    @property
    def enabled(self):
        return self.path.exists()

    @contextmanager
    def _database(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        fd=os.open(self.path,os.O_WRONLY|os.O_CREAT,0o600)
        os.close(fd)
        connection=sqlite3.connect(self.path)
        try:
            with connection:
                connection.execute("CREATE TABLE IF NOT EXISTS users (name TEXT PRIMARY KEY, role TEXT, salt BLOB, digest BLOB)")
                connection.execute("CREATE TABLE IF NOT EXISTS activity (occurred INTEGER, actor TEXT, action TEXT)")
                yield connection
        finally:
            connection.close()

    @staticmethod
    def _hash(password,salt):
        return hashlib.pbkdf2_hmac("sha256",password.encode("utf-8"),salt,600000)

    def _log(self,action,name=None):
        if self.enabled:
            with self._database() as database:
                database.execute("INSERT INTO activity VALUES (?, ?, ?)",(int(time.time()),name or "-",action))

    def add(self,name,password,role):
        if (not isinstance(name,str) or not name.strip() or not name.isprintable() or len(name)>64
                or not isinstance(password,str) or not 12<=len(password)<=256 or role not in ROLE_PERMISSIONS):
            raise ValueError("Use a printable account name, a supported role, and a password of 12–256 characters")
        first=not self.enabled
        if not first and not self.allows("users"):
            raise PermissionError("Administrator session required")
        if first and role!="Administrator":
            raise PermissionError("The first account must be an Administrator")
        salt=secrets.token_bytes(24)
        digest=self._hash(password,salt)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        if first:
            fd=os.open(self.path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            os.close(fd)
        try:
            with self._database() as database:
                database.execute("INSERT INTO users VALUES (?, ?, ?, ?)",(name.strip().casefold(),role,salt,digest))
        except sqlite3.IntegrityError as exc:
            raise ValueError("That account already exists") from exc
        self._log("create account",name.strip().casefold())

    def login(self,name,password):
        self.lock()
        if not self.enabled or self.clock()<self.retry_at or not isinstance(password,str) or len(password)>256:
            return False
        name=name.strip().casefold()
        with self._database() as database:
            row=database.execute("SELECT role,salt,digest FROM users WHERE name=?",(name,)).fetchone()
        role,salt,digest=row or (None,b"\0"*24,b"\0"*32)
        matched=hmac.compare_digest(self._hash(password,salt),digest)
        if not matched or role not in ROLE_PERMISSIONS:
            self.retry_at=self.clock()+1
            self._log("login rejected",name)
            return False
        self.session=(name,role,self.clock())
        self._log("login",name)
        return True

    def lock(self):
        previous,self.session=self.session,None
        if previous:
            self._log("lock",previous[0])

    def touch(self):
        """Operator activity (a click or key in the console) keeps a live session from timing out.
        An expired session stays expired: this never revives one."""
        if self.session is None:
            return
        if self.clock()-self.session[2]>=self.timeout:
            self.lock()
            return
        name,role,_=self.session
        self.session=(name,role,self.clock())

    @property
    def signed_in(self):
        return self.session is not None and self.clock()-self.session[2]<self.timeout

    def allows(self,command,*,simulation=False,audit=True):
        if not self.enabled:
            return command!="hardware"
        if self.session is not None and self.clock()-self.session[2]>=self.timeout:
            self.lock()
        if self.session is None:
            return False
        name,role,_=self.session
        allowed=command in ROLE_PERMISSIONS[role] or role=="Trainee" and simulation and command in {"play","blackout"}
        if audit:
            self._log(("allow " if allowed else "deny ")+command,name)
        if allowed and audit:
            self.session=(name,role,self.clock())
        return allowed
