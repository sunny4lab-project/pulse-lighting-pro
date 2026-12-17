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
