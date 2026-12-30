"""The form for the first sign-in (Phase 8, fix 4)."""
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock

import operator_form


class RuleTests(unittest.TestCase):
    def test_each_step_says_what_is_missing(self):
        t = operator_form.trouble
        self.assertIn("user name", t("", "", ""))
        self.assertIn("12 characters", t("sam", "", ""))
        self.assertIn("5 to go", t("sam", "sevenab", ""))
        self.assertIn("same password", t("sam", "a" * 12, "aaa"))
        self.assertIn("not the same", t("sam", "a" * 12, "b" * 12))
        self.assertEqual(t("sam", "a" * 12, "a" * 12), "")


class FormTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        env = mock.patch.dict("os.environ", {"XDG_CONFIG_HOME": cls.folder.name, "LOCALAPPDATA": cls.folder.name})
        env.start()
        cls.addClassCleanup(env.stop)
        try:
            cls.root = tk.Tk()
        except tk.TclError as error:
            raise unittest.SkipTest(f"no display: {error}")
        cls.addClassCleanup(cls.root.destroy)
        from enterprise_console import EnterpriseConsole
        cls.app = EnterpriseConsole(cls.root)

    def setUp(self):
        from local_operators import LocalOperators
        path = Path(tempfile.mkdtemp(dir=self.folder.name)) / "operators.sqlite3"
        from secret_store import SecretStore                           # a file here, never this computer's own Keychain
        self.app.operators = LocalOperators(path, secrets_store=SecretStore(path.parent / "secrets", platform="linux"))
        held = getattr(self.app, "create_account_form", None)
        if held is not None and held.window.winfo_exists():
            held.window.destroy()
        self.assertFalse(self.app.operators.enabled)

    def fill(self, form, name, password, again=None):
        form.values["name"].set(name)
        form.values["password"].set(password)
        form.values["again"].set(password if again is None else again)

    def test_first_account_from_the_accounts_button(self):
        form = self.app.operator_accounts()
        self.fill(form, "sam", "short")
        form.submit()
        self.assertTrue(form.window.winfo_exists(), "nothing closes before the account exists")
        self.assertFalse(self.app.operators.enabled)
        self.assertIn("7 to go", form.status.cget("text"))
        self.fill(form, "sam", "a long enough one")
        self.assertEqual(str(form.button.cget("state")), "normal")
        form.submit()
        self.assertFalse(form.window.winfo_exists())
        self.assertEqual(self.app.operators.session[:2], ("sam", "Administrator"))
        self.assertTrue(self.app.command_allowed("hardware", notify=False))

    def test_a_refused_step_leads_to_the_form_and_goes_on_after_it(self):
        done = []
        self.assertFalse(self.app.command_allowed("hardware"))
        form = self.app.create_account_form
        self.assertTrue(form.window.winfo_exists())
        self.assertIs(self.app.sign_in(on_success=lambda: done.append(1)), form.window)
        self.fill(form, "sam", "a long enough one")
        form.submit()
        self.root.update()
        self.assertTrue(self.app.operators.signed_in)

    def test_the_second_person_needs_the_administrator(self):
        self.app.operators.add("sam", "a long enough one", "Administrator")
        self.app.operators.login("sam", "a long enough one")
        self.app.operators.step_up("sam", "a long enough one")
        form = operator_form.open_create_account(self.app)
        self.fill(form, "sam", "another long one")
        form.submit()
        self.assertIn("already exists", form.status.cget("text"))
        self.fill(form, "lee", "another long one")
        form.submit()
        self.assertEqual(self.app.operators.session[0], "sam", "adding somebody does not sign you out")
        self.app.operators.lock()
        form = operator_form.open_create_account(self.app)
        self.fill(form, "kim", "another long one")
        form.submit()
        self.assertTrue(form.window.winfo_exists())
        self.assertFalse(self.app.operators.login("kim", "another long one"))

    def widgets(self, window):
        found, line = {}, [window]
        while line:
            widget = line.pop()
            line += widget.winfo_children()
            if widget.winfo_class() in ("TButton", "TCheckbutton"):
                found[str(widget.cget("text"))] = widget
            elif widget.winfo_class() == "TEntry":
                found["password" if str(widget.cget("show")) else "name"] = widget
        return found

    def restarted(self):
        from local_operators import LocalOperators
        held = self.app.operators
        return LocalOperators(held.path, secrets_store=held.secrets)

    def test_the_first_account_can_stay_signed_in(self):
        form = self.app.operator_accounts()
        self.assertFalse(form.keep.get(), "never without being asked for")
        self.widgets(form.window)[operator_form.KEEP_WORDS].invoke()
        self.fill(form, "sam", "a long enough one")
        form.submit()
        self.assertTrue(self.app.operators.stays)
        self.assertTrue(self.restarted().restore())

    def test_the_sign_in_window_keeps_one_signed_in(self):
        self.app.operators.add("sam", "a long enough one", "Administrator")
        done = []
        window = self.app.sign_in(on_success=lambda: done.append(1))
        parts = self.widgets(window)
        parts["name"].insert(0, "sam")
        parts["password"].insert(0, "a long enough one")
        parts[operator_form.KEEP_WORDS].invoke()
        parts["Sign in"].invoke()
        self.root.update()
        self.assertEqual(done, [1])
        self.assertFalse(window.winfo_exists())
        self.assertTrue(self.restarted().restore())
        self.assertNotIn(operator_form.KEEP_WORDS, self.widgets(self.app.sign_in(step_up=True)), "not for one restricted change")
        self.app.sign_in_window.destroy()

    def test_a_volunteer_is_told_who_can_switch_it_on(self):
        held = self.app.operators
        held.add("sam", "a long enough one", "Administrator")
        held.login("sam", "a long enough one")
        held.add("kim", "another long one", "Operator")
        held.lock()
        done = []
        window = self.app.sign_in(on_success=lambda: done.append(1))
        parts = self.widgets(window)
        parts["name"].insert(0, "kim")
        parts["password"].insert(0, "another long one")
        parts[operator_form.KEEP_WORDS].invoke()
        parts["Sign in"].invoke()
        self.root.update()
        self.assertTrue(held.signed_in)
        self.assertTrue(window.winfo_exists())
        self.assertEqual(done, [])
        self.widgets(window)["Go on"].invoke()
        self.root.update()
        self.assertEqual(done, [1])
        self.assertFalse(window.winfo_exists())

    def test_escape_is_blackout(self):
        self.app.set_black(False)
        form = self.app.operator_accounts()
        form.window.update()
        form.window.focus_force()
        form.window.update()
        form.window.event_generate("<Escape>")
        self.root.update()
        self.assertTrue(self.app.patch.blackout)


if __name__ == "__main__":
    unittest.main()
