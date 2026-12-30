import sqlite3
from contextlib import closing
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest

from local_operators import LocalOperators


class LocalOperatorTests(unittest.TestCase):
    def test_bootstrap_role_switch_timeout_and_audit(self):
        with TemporaryDirectory() as directory:
            path=Path(directory)/"operators.sqlite3"
            now=[0]
            service=LocalOperators(path,clock=lambda:now[0],timeout=10)
            self.assertFalse(service.allows("hardware"))
            with self.assertRaises(PermissionError):
                service.add("junior","practice-password","Trainee")
            service.add("admin","administrator-pass","Administrator")
            self.assertFalse(service.allows("patch"))
            self.assertTrue(service.login("admin","administrator-pass"))
            service.add("junior","practice-password","Trainee")
            service.add("operator","operator-password","Operator")
            service.add("engineer","engineer-password","Lighting Engineer")
            self.assertTrue(service.login("junior","practice-password"))
            self.assertFalse(service.allows("patch",simulation=True))
            self.assertFalse(service.allows("play"))
            self.assertTrue(service.allows("play",simulation=True))
            with self.assertRaises(PermissionError):
                service.add("bypass","attempted-password","Administrator")
            self.assertTrue(service.login("operator","operator-password"))
            self.assertTrue(service.allows("blackout"))
            self.assertFalse(service.allows("hardware"))
            self.assertTrue(service.login("engineer","engineer-password"))
            self.assertTrue(service.allows("hardware"))
            now[0]=11
            self.assertFalse(service.allows("hardware",audit=False))
            self.assertFalse(service.login("engineer","wrong-password"))
            self.assertFalse(service.login("engineer","engineer-password"))
            now[0]=12
            self.assertTrue(service.login("engineer","engineer-password"))
            with closing(sqlite3.connect(path)) as database:
                actions={action for action, in database.execute("SELECT action FROM activity")}
                self.assertTrue({"login","deny hardware","lock","login rejected"}<=actions)
            self.assertNotIn(b"administrator-pass",path.read_bytes())


class ActivityTests(unittest.TestCase):
    def test_activity_keeps_session_but_never_revives_expired(self):
        with TemporaryDirectory() as directory:
            now=[0]
            service=LocalOperators(Path(directory)/"operators.sqlite3",clock=lambda:now[0],timeout=10)
            service.add("admin","administrator-pass","Administrator")
            self.assertTrue(service.login("admin","administrator-pass"))
            for step in range(1,6):
                now[0]=step*8; service.touch()          # active operator: never times out
            self.assertTrue(service.signed_in)
            self.assertTrue(service.allows("hardware",audit=False))
            now[0]+=11
            self.assertFalse(service.signed_in)
            service.touch()                             # idle past the timeout: stays locked
            self.assertIsNone(service.session)
            self.assertFalse(service.allows("hardware",audit=False))


class ShowKeepsSessionTests(unittest.TestCase):
    def test_idle_lock_waits_while_a_show_is_running(self):
        from types import SimpleNamespace
        from enterprise_console import EnterpriseConsole
        with TemporaryDirectory() as directory:
            now=[0]
            service=LocalOperators(Path(directory)/"operators.sqlite3",clock=lambda:now[0],timeout=10)
            service.add("admin","administrator-pass","Administrator")
            self.assertTrue(service.login("admin","administrator-pass"))
            running=[True]
            console=SimpleNamespace(operators=service, show_in_progress=lambda: running[0])
            for second in range(1, 40):                 # a 40 s stretch with nobody touching the console
                now[0]=second
                EnterpriseConsole.keep_session_during_show(console)
            self.assertTrue(service.signed_in)          # GO still works without a sign-in prompt
            running[0]=False                            # show over: the idle timer applies again
            now[0]+=11
            EnterpriseConsole.keep_session_during_show(console)
            self.assertFalse(service.signed_in)

    def test_a_locked_console_is_not_unlocked_by_a_running_show(self):
        from types import SimpleNamespace
        from enterprise_console import EnterpriseConsole
        with TemporaryDirectory() as directory:
            now=[0]
            service=LocalOperators(Path(directory)/"operators.sqlite3",clock=lambda:now[0],timeout=10)
            service.add("admin","administrator-pass","Administrator")
            service.login("admin","administrator-pass")
            service.lock()
            console=SimpleNamespace(operators=service, show_in_progress=lambda: True)
            self.assertFalse(EnterpriseConsole.keep_session_during_show(console))
            self.assertIsNone(service.session)


class TrustedWorkstationTests(unittest.TestCase):
    def make(self, directory, now, wall=None):
        from secret_store import SecretStore
        return LocalOperators(Path(directory) / "operators.sqlite3", clock=lambda: now[0],
                              secrets_store=SecretStore(Path(directory) / "secrets", platform="linux"),
                              wall=wall or (lambda: 1_000_000))

    def test_remembered_operator_is_restored_after_restart_until_locked(self):
        import os
        with TemporaryDirectory() as directory:
            now = [0]
            first = self.make(directory, now)
            first.add("admin", "administrator-pass", "Administrator")
            self.assertTrue(first.login("admin", "administrator-pass"))
            first.configure_workstation(trusted=True)
            self.assertEqual(first.timeout, 0)                       # no idle lock on a trusted workstation
            token_file = Path(directory) / "secrets" / "operator-session.secret"
            if os.name != "nt":                                      # Windows has no POSIX modes
                self.assertEqual(os.stat(token_file).st_mode & 0o777, 0o600)
            token = token_file.read_bytes()
            with closing(sqlite3.connect(Path(directory) / "operators.sqlite3")) as database:
                stored = database.execute("SELECT token_hash FROM remembered").fetchall()
            self.assertEqual(len(stored), 1)
            self.assertNotIn(token, (Path(directory) / "operators.sqlite3").read_bytes())
            # Restart: a new process restores the operator without a password.
            second = self.make(directory, now)
            self.assertTrue(second.restore())
            self.assertTrue(second.restored)
            self.assertEqual(second.session[:2], ("admin", "Administrator"))
            self.assertTrue(second.allows("hardware", audit=False))
            now[0] = 10 ** 6
            self.assertTrue(second.signed_in)                       # trusted: no idle timeout
            second.lock()                                           # deliberate lock forgets the token
            third = self.make(directory, now)
            self.assertFalse(third.restore())
            self.assertFalse(token_file.exists())

    def test_restricted_changes_need_a_recent_administrator_password(self):
        with TemporaryDirectory() as directory:
            now = [0]
            service = self.make(directory, now)
            service.add("admin", "administrator-pass", "Administrator")
            self.assertTrue(service.login("admin", "administrator-pass"))
            self.assertTrue(service.allows("users", audit=False))   # a password sign-in counts for 5 minutes
            service.configure_workstation(trusted=True)
            restored = self.make(directory, now)
            self.assertTrue(restored.restore())
            self.assertTrue(restored.allows("play", audit=False))
            self.assertFalse(restored.allows("users", audit=False))  # restored session: ask again
            self.assertTrue(restored.needs_step_up("workstation"))
            with self.assertRaises(PermissionError):
                restored.configure_workstation(timeout_minutes=30)
            self.assertFalse(restored.step_up("admin", "wrong-password-x"))
            now[0] += 2
            self.assertTrue(restored.step_up("admin", "administrator-pass"))
            restored.configure_workstation(timeout_minutes=30)
            self.assertEqual(restored.timeout, 1800)
            now[0] += 301
            self.assertFalse(restored.allows("users", audit=False))
            self.assertTrue(restored.allows("patch", audit=False))

    def test_step_up_can_be_turned_off_and_operators_cannot_change_the_workstation(self):
        with TemporaryDirectory() as directory:
            now = [0]
            service = self.make(directory, now)
            service.add("admin", "administrator-pass", "Administrator")
            self.assertTrue(service.login("admin", "administrator-pass"))
            service.add("volunteer", "volunteer-password", "Operator")
            service.configure_workstation(trusted=True, step_up=False)
            self.assertTrue(service.login("volunteer", "volunteer-password"))
            with self.assertRaises(PermissionError):
                service.configure_workstation(trusted=False)
            restored = self.make(directory, now)
            self.assertTrue(restored.restore())
            self.assertEqual(restored.session[0], "volunteer")
            self.assertFalse(restored.allows("hardware", audit=False))
            self.assertTrue(restored.allows("play", audit=False))

    def test_untrusted_default_timeout_and_stale_or_deleted_tokens(self):
        with TemporaryDirectory() as directory:
            now, wall = [0], [1_000_000]
            service = self.make(directory, now, wall=lambda: wall[0])
            self.assertEqual(service.timeout, 900)
            service.add("admin", "administrator-pass", "Administrator")
            self.assertTrue(service.login("admin", "administrator-pass"))
            service.configure_workstation(trusted=True)
            wall[0] += 31 * 86400                                  # remembered for at most 30 days
            later = self.make(directory, now, wall=lambda: wall[0])
            self.assertFalse(later.restore())
            fresh = self.make(directory, now, wall=lambda: wall[0])
            self.assertTrue(fresh.login("admin", "administrator-pass"))
            with closing(sqlite3.connect(Path(directory) / "operators.sqlite3")) as database:
                database.execute("DELETE FROM users WHERE name='admin'")
                database.commit()
            self.assertFalse(self.make(directory, now, wall=lambda: wall[0]).restore())

    def test_a_trial_never_touches_the_sign_in_of_the_installed_console(self):
        from types import SimpleNamespace
        from secret_store import SERVICE, SecretStore
        chain = {}

        def security(command, **_more):
            if "find" in command[1]:
                kept = chain.get(command[command.index("-s") + 1])
                return SimpleNamespace(returncode=0 if kept else 44, stdout=kept or "")
            name = command[command.index("-s") + 1]
            chain.pop(name, None) if "delete" in command[1] else chain.update({name: command[-1]})
            return SimpleNamespace(returncode=0, stdout="")
        home = Path.home() / ".config"
        console, trial = (SecretStore(home / name / "PulseLightingPro" / "secrets" if name else home / "PulseLightingPro" / "secrets", platform="darwin", runner=security)
                          for name in ("", "PulseLightingPro-Trial10"))
        if console.backend != "macOS Keychain":
            self.skipTest("a Mac's Keychain")
        console.save("operator-session", b"sunday")
        self.assertEqual(set(chain), {SERVICE}, "the installed console finds what it stored before")
        trial.save("operator-session", b"trial")
        self.assertEqual((console.load("operator-session"), trial.load("operator-session")), (b"sunday", b"trial"))
        trial.delete("operator-session")
        self.assertEqual(console.load("operator-session"), b"sunday")

    def test_the_box_keeps_an_administrator_signed_in(self):
        with TemporaryDirectory() as directory:
            now, wall = [0], [1_000_000]
            service = self.make(directory, now, wall=lambda: wall[0])
            service.add("admin", "administrator-pass", "Administrator")
            self.assertTrue(service.login("admin", "administrator-pass", keep=False))
            self.assertFalse(service.stays)
            self.assertEqual(service.timeout, 900)
            self.assertTrue(service.login("admin", "administrator-pass", keep=True))
            self.assertTrue(service.stays)
            now[0] += 10 ** 6
            self.assertTrue(service.signed_in, "never signed out for being idle")
            for _ in range(4):                                      # used every 20 days: the 30 days start again each time
                wall[0] += 20 * 86400
                service = self.make(directory, now, wall=lambda: wall[0])
                self.assertTrue(service.restore())
                self.assertTrue(service.stays)
            for _ in range(3):                                      # the same with a console that is never closed
                wall[0] += 20 * 86400
                service.touch()
            self.assertTrue(self.make(directory, now, wall=lambda: wall[0]).restore())
            service.lock()                                          # locking on purpose still asks for the password
            self.assertFalse(self.make(directory, now, wall=lambda: wall[0]).restore())

    def test_only_this_time_on_a_trusted_computer(self):
        with TemporaryDirectory() as directory:
            now = [0]
            service = self.make(directory, now)
            service.add("admin", "administrator-pass", "Administrator")
            self.assertTrue(service.login("admin", "administrator-pass", keep=True))
            self.assertTrue(service.login("admin", "administrator-pass", keep=False))
            self.assertTrue(service.trusted)
            self.assertFalse(service.stays)
            self.assertFalse(self.make(directory, now).restore())
            now[0] += 901
            self.assertFalse(service.signed_in)
            self.assertTrue(service.login("admin", "administrator-pass", keep=True))
            self.assertEqual(service.timeout, 0)

    def test_an_operator_cannot_switch_it_on_but_uses_it_once_it_is_on(self):
        with TemporaryDirectory() as directory:
            now = [0]
            service = self.make(directory, now)
            service.add("admin", "administrator-pass", "Administrator")
            service.login("admin", "administrator-pass")
            service.add("volunteer", "volunteer-password", "Operator")
            self.assertTrue(service.login("volunteer", "volunteer-password", keep=True))
            self.assertFalse(service.trusted)
            self.assertFalse(service.stays)
            self.assertFalse(self.make(directory, now).restore())
            service.login("admin", "administrator-pass", keep=True)
            service.login("volunteer", "volunteer-password", keep=True)
            again = self.make(directory, now)
            self.assertTrue(again.restore())
            self.assertEqual(again.session[:2], ("volunteer", "Operator"))
            self.assertFalse(again.allows("hardware", audit=False))

    def test_a_wrong_password_signs_nobody_out(self):
        with TemporaryDirectory() as directory:
            now = [0]
            service = self.make(directory, now)
            service.add("admin", "administrator-pass", "Administrator")
            service.login("admin", "administrator-pass", keep=True)
            self.assertFalse(service.login("admin", "not the password"))
            self.assertTrue(service.stays)
            self.assertTrue(self.make(directory, now).restore())

    def test_a_computer_that_cannot_store_it_says_so(self):
        import subprocess
        with TemporaryDirectory() as directory:
            service = self.make(directory, [0])
            def refuse(*_args):
                raise subprocess.TimeoutExpired("security", 10)
            service.secrets.save = refuse
            service.add("admin", "administrator-pass", "Administrator")
            self.assertTrue(service.login("admin", "administrator-pass", keep=True))
            self.assertTrue(service.signed_in)
            self.assertFalse(service.stays)
