"""Offline operator identities and a fail-closed privileged command policy.

Trusted Workstation Mode (off until an Administrator turns it on):
- the signed-in operator is remembered on this OS account and restored after a restart, without a
  password, through a random token: the database keeps only its SHA-256, the token itself is in the
  OS secret store (macOS Keychain, Windows DPAPI, or a user-only file);
- the tick box "Keep me signed in on this computer" in the sign-in window switches it on (an Administrator, once);
  the sign-in ends by itself only when the console was not used for 30 days;
- the idle timeout is configurable and off by default on a trusted workstation;
- Lock console and Switch operator end the session and forget the token, so a locked console
  needs a password again, also after a restart;
- restricted changes (accounts, workstation settings) can still ask for an Administrator password,
  which then holds for five minutes.
Locking never stops playback or output: the console code lets scheduled playback continue and
keeps Blackout and Output OFF available whatever the session state.
"""
import hashlib
from contextlib import contextmanager
import hmac
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess
import time


ROLE_PERMISSIONS={
    "Administrator":{"users","workstation","hardware","patch","record","play","training","blackout"},
    "Lighting Engineer":{"hardware","patch","record","play","training","blackout"},
    "Operator":{"play","training","blackout"},
    "Trainee":{"training"},
}


RESTRICTED={"users","workstation"}
STEP_UP_SECONDS=300
UNTRUSTED_TIMEOUT=900
TIMEOUT_CHOICES=(0,5,15,30,60,240)       # minutes; 0 = no automatic lock
REMEMBER_DAYS=30
TOKEN_ACCOUNT="operator-session"


class LocalOperators:
    def __init__(self,path,*,clock=time.monotonic,timeout=None,secrets_store=None,wall=time.time):
        self.path=Path(path)
        self.clock=clock
        self.wall=wall
        self.explicit_timeout=timeout
        self.session=None
        self.retry_at=0
        self.restored=False
        self.admin_until=None
        self.this_time_only=False       # signed in without staying signed in, although the workstation is trusted
        self.remembered_at=None         # when the remembered sign-in was last renewed; None: this session is not remembered
        if secrets_store is None:
            from secret_store import SecretStore
            secrets_store=SecretStore(self.path.parent/"secrets")
        self.secrets=secrets_store
        self.settings=self._load_settings()

    # ---- workstation settings
    DEFAULT_SETTINGS={"trusted":False,"timeout_minutes":None,"step_up":True,"remembered_name":""}

    def _load_settings(self):
        settings=dict(self.DEFAULT_SETTINGS)
        if not self.enabled:
            return settings
        try:
            with self._database() as database:
                for key,value in database.execute("SELECT key,value FROM settings"):
                    if key in ("trusted","step_up"):
                        settings[key]=value=="1"
                    elif key=="timeout_minutes" and value.isdigit() and int(value) in TIMEOUT_CHOICES:
                        settings[key]=int(value)
                    elif key=="remembered_name" and len(value)<=64:
                        settings[key]=value
        except (OSError,sqlite3.Error):
            pass
        return settings

    def _save_setting(self,key,value):
        stored="1" if value is True else "0" if value is False else str(value)
        with self._database() as database:
            database.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)",(key,stored))
        self.settings[key]=value

    @property
    def trusted(self):
        return bool(self.settings.get("trusted"))

    @property
    def timeout(self):
        """Idle seconds before the console locks; 0 means never."""
        if self.explicit_timeout is not None:
            return self.explicit_timeout
        minutes=self.settings.get("timeout_minutes")
        if self.this_time_only and not minutes:
            return UNTRUSTED_TIMEOUT
        if minutes is None:
            return 0 if self.trusted else UNTRUSTED_TIMEOUT
        return minutes*60

    @timeout.setter
    def timeout(self,value):
        self.explicit_timeout=value

    def _expired(self,last):
        return self.timeout>0 and self.clock()-last>=self.timeout

    def configure_workstation(self,*,trusted=None,timeout_minutes=None,step_up=None):
        """Administrator only (and, with step-up on, a recent password)."""
        if not self.allows("workstation"):
            raise PermissionError("Administrator sign-in required")
        if trusted is not None:
            self._save_setting("trusted",bool(trusted))
            if not trusted:
                self.forget_workstation()
            elif self.session is not None:
                self._remember(self.session[0],self.session[1])
        if timeout_minutes is not None:
            if timeout_minutes not in TIMEOUT_CHOICES:
                raise ValueError("Unsupported session timeout")
            self._save_setting("timeout_minutes",timeout_minutes)
        if step_up is not None:
            self._save_setting("step_up",bool(step_up))
        self._log("workstation settings",self.session[0] if self.session else None)

    # ---- remembered operator
    @property
    def stays(self):
        """The operator signed in now is still signed in after a restart."""
        return self.session is not None and self.trusted and self.remembered_at is not None

    def _renew(self):
        """The 30 days count from the last use, not from the password. Written at most once a day."""
        if self.remembered_at is None or 0<=self.wall()-self.remembered_at<86400:
            return
        self.remembered_at=self.wall()
        try:
            with self._database() as database:
                database.execute("UPDATE remembered SET created=?",(int(self.remembered_at),))
        except (OSError,sqlite3.Error):
            pass                        # tried again tomorrow; the session itself goes on

    def _remember(self,name,role):
        self.remembered_at=None
        if not self.trusted:
            return
        token=secrets.token_bytes(32)
        digest=hashlib.sha256(token).digest()
        try:
            self.secrets.save(TOKEN_ACCOUNT,token)
        except (OSError,subprocess.SubprocessError):
            return
        with self._database() as database:
            database.execute("DELETE FROM remembered")
            database.execute("INSERT INTO remembered VALUES (?, ?, ?)",(digest,name,int(self.wall())))
        self.remembered_at=self.wall()
        self._save_setting("remembered_name",name)

    def forget_workstation(self):
        """Drop the remembered session (token and its hash)."""
        self.remembered_at=None
        try:
            self.secrets.delete(TOKEN_ACCOUNT)
        except OSError:
            pass
        if self.enabled:
            with self._database() as database:
                database.execute("DELETE FROM remembered")

    def restore(self):
        """Restore the remembered operator on a trusted workstation. Returns True when signed in."""
        if not self.enabled or not self.trusted or self.session is not None:
            return self.session is not None
        try:
            token=self.secrets.load(TOKEN_ACCOUNT)
        except OSError:
            token=None
        if not token:
            return False
        digest=hashlib.sha256(token).digest()
        with self._database() as database:
            row=database.execute("SELECT remembered.name,users.role,remembered.created FROM remembered "
                                 "JOIN users ON users.name=remembered.name WHERE token_hash=?",(digest,)).fetchone()
        if row is None or row[1] not in ROLE_PERMISSIONS or self.wall()-row[2]>REMEMBER_DAYS*86400:
            self.forget_workstation()
            return False
        self.session=(row[0],row[1],self.clock())
        self.remembered_at=row[2]
        self._renew()
        self.restored=True
        self.admin_until=None
        self._log("session restored",row[0])
        return True

    def step_up(self,name,password):
        """Administrator password for restricted changes; holds for five minutes."""
        if not isinstance(password,str) or len(password)>256 or self.clock()<self.retry_at:
            return False
        name=name.strip().casefold()
        with self._database() as database:
            row=database.execute("SELECT role,salt,digest FROM users WHERE name=?",(name,)).fetchone()
        role,salt,digest=row or (None,b"\0"*24,b"\0"*32)
        if role!="Administrator" or not hmac.compare_digest(self._hash(password,salt),digest):
            self.retry_at=self.clock()+1
            self._log("step-up rejected",name)
            return False
        self.admin_until=self.clock()+STEP_UP_SECONDS
        self._log("step-up",name)
        return True

    def needs_step_up(self,command):
        return (command in RESTRICTED and self.enabled and self.settings.get("step_up", True)
                and (self.admin_until is None or self.clock()>=self.admin_until))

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
                connection.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
                connection.execute("CREATE TABLE IF NOT EXISTS remembered (token_hash BLOB PRIMARY KEY, name TEXT, "
                                   "created INTEGER)")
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
            raise PermissionError("Administrator session required" if not self.needs_step_up("users")
                                  else "Enter the Administrator password to change accounts")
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

    def login(self,name,password,keep=None):
        """keep: True stays signed in on this computer (an Administrator switches that on for the computer; others
        stay signed in once it is on), False only this time, None as the computer is set. A wrong password never
        signs out the person who is signed in."""
        if self.session is not None and self._expired(self.session[2]):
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
        self.lock()
        self.session=(name,role,self.clock())
        self.restored=False
        self.this_time_only=keep is False
        # A password sign-in by an Administrator counts as the step-up for five minutes.
        self.admin_until=self.clock()+STEP_UP_SECONDS if role=="Administrator" else None
        self._log("login",name)
        if keep and not self.trusted and role=="Administrator":
            self.configure_workstation(trusted=True,timeout_minutes=0)      # remembers this sign-in too
        elif keep is not False:
            self._remember(name,role)
        return True

    def lock(self,*,forget=True):
        """End the session. A deliberate lock also forgets the remembered token, so the console
        asks for a password again (also after a restart). Never stops playback or output."""
        previous,self.session=self.session,None
        self.admin_until=None
        self.restored=False
        self.this_time_only=False
        if forget and previous and self.enabled:
            self.forget_workstation()
        if previous:
            self._log("lock",previous[0])

    def touch(self):
        """Operator activity (a click or key in the console) keeps a live session from timing out.
        An expired session stays expired: this never revives one."""
        if self.session is None:
            return
        if self._expired(self.session[2]):
            self.lock()
            return
        name,role,_=self.session
        self.session=(name,role,self.clock())
        self._renew()

    @property
    def signed_in(self):
        return self.session is not None and not self._expired(self.session[2])

    def allows(self,command,*,simulation=False,audit=True):
        if not self.enabled:
            return command!="hardware"
        if self.session is not None and self._expired(self.session[2]):
            self.lock()
        if self.session is None:
            return False
        name,role,_=self.session
        allowed=command in ROLE_PERMISSIONS[role] or role=="Trainee" and simulation and command in {"play","blackout"}
        if allowed and self.needs_step_up(command):
            allowed=False
        if audit:
            self._log(("allow " if allowed else "deny ")+command,name)
        if allowed and audit:
            self.session=(name,role,self.clock())
        return allowed
