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
        self.app.operators = LocalOperators(path)                      # a computer without accounts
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
