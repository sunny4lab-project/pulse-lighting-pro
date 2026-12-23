import subprocess
import sys
import unittest

import macos_startup


class ReopenQuestionTests(unittest.TestCase):
    def test_setting_is_for_this_process_only(self):
        code = "import macos_startup; print(macos_startup.skip_reopen_question())"
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
        self.assertEqual(done.stdout.strip(), str(sys.platform == "darwin"), done.stderr)
        if sys.platform == "darwin":
            saved = subprocess.run(["defaults", "read", "org.python.python", "ApplePersistenceIgnoreState"],
                                   capture_output=True, text=True, timeout=30)
            self.assertNotEqual(saved.returncode, 0, "nothing may be written to the user's settings")

    def test_the_console_sets_it_before_its_window(self):
        source = open(macos_startup.__file__.replace("macos_startup.py", "enterprise_console.py"), encoding="utf-8").read()
        main = source[source.index('if __name__=="__main__":'):]
        self.assertLess(main.index("skip_reopen_question()"), main.index("tk.Tk()"))


if __name__ == "__main__":
    unittest.main()
