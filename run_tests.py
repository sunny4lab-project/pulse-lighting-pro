"""Runs every test file in a process of its own, one after another, and says what failed.

    python run_tests.py [test_file.py ...]

One process per file: several Tk interpreters in one process can hang on macOS, and a crash in one file would hide the
rest. On GitHub each failing file also becomes an annotation, so its error can be read without opening the log."""
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

SMALL_SCREEN = "this screen does not fit"      # a window test that could not get its size skips with these words
LIMIT = 900         # seconds for one file


class Witness:
    """A process of its own that only looks at the clock. When it stands still too, the machine did, and not the program under test."""
    CODE = """import sys,time
last,worst=time.monotonic(),0.0
while True:
    time.sleep(.25); now=time.monotonic()
    if now-last-.25>worst+.5:
        worst=now-last-.25; open(sys.argv[1],'w').write(f'{worst:.1f}')
    last=now
"""

    def __enter__(self):
        handle, self.path = tempfile.mkstemp(prefix="pulse-witness-")
        os.close(handle)
        self.process = subprocess.Popen([sys.executable, "-c", self.CODE, self.path], stdin=subprocess.DEVNULL)
        return self

    def longest(self):
        time.sleep(.6)
        with open(self.path) as text:
            return float(text.read() or 0)

    def __exit__(self, *_error):
        self.process.kill()
        self.process.wait()
        os.remove(self.path)


def run(path):
    began = time.time()
    command = [sys.executable, "-X", "faulthandler", "-m", "unittest", "-v", path[:-3]]
    if os.environ.get("GITHUB_ACTIONS") and sys.platform == "win32" and "EnterpriseConsole(" in open(path, encoding="utf-8").read():
        command = [sys.executable, "trace_window.py", "--quiet", "--limit", "240", path[:-3]]      # a hang there names its cause
    settings = tempfile.mkdtemp(prefix="pulse-tests-")           # never the settings of this computer, nor those another test file left
    try:
        done = subprocess.run(command, env={**os.environ, "XDG_CONFIG_HOME": settings, "LOCALAPPDATA": settings},
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=LIMIT)
        code, output = done.returncode, done.stdout
    except subprocess.TimeoutExpired as late:
        code, output = "timeout", late.stdout or b""
    finally:
        shutil.rmtree(settings, ignore_errors=True)
    text = output.decode("utf-8", "replace")
    count = re.search(r"^Ran (\d+) test", text, re.M)
    skipped = re.search(r"skipped=(\d+)", text)
    return code, text, int(count.group(1)) if count else 0, int(skipped.group(1)) if skipped else 0, time.time() - began


def needs_screen(test, root, size):
    """Skip ``test`` when the window system did not give ``root`` the size asked for ("1536x1024"): the layout under
    test never appeared. GitHub's Windows machines start with a 1024 x 768 screen."""
    width, height = map(int, size.split("+")[0].split("x"))
    if root.winfo_width() < width - 24 or root.winfo_height() < height - 90:
        test.skipTest(f"{SMALL_SCREEN} {size}: the window is {root.winfo_width()}x{root.winfo_height()}")


def reasons(text, room=3500):
    """The failure reports without the list of passed tests."""
    at = text.find("=" * 70)
    return (text[at:] if at >= 0 else text)[:room]


def main():
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    files = sys.argv[1:] or sorted(glob.glob("test_*.py"))
    import qualification
    qualification.stand_aside("The test suite")
    failed, total, skipped = [], 0, 0
    for path in files:
        with Witness() as witness:
            code, text, count, left_out, seconds = run(path)
            still = witness.longest() if code != 0 or seconds > 120 else 0
        if still > 20:
            print(f"::warning title={path} on {sys.platform}::the machine itself stood still for {still:.0f} s, seen by a second process", flush=True)
        if (code not in (0, "timeout") or still > 20) and code != 0 and os.environ.get("GITHUB_ACTIONS"):      # a window that hangs is a fault, not a stall
            # Shared machines stall now and then, and some tests measure milliseconds: one more try, and it is said.
            first = reasons(text, 900)
            code, text, count, left_out, seconds = run(path)
            if code == 0:
                note = f"failed once, passed on the second try%0A{first}".replace("\r", "").replace("\n", "%0A")
                print(f"::warning title={path} on {sys.platform}::{note}", flush=True)
        if SMALL_SCREEN in text:
            print(f"::notice title={path} on {sys.platform}::{text.count(SMALL_SCREEN)} window tests skipped: small screen", flush=True)
        total, skipped = total + count, skipped + left_out
        print(f"{'ok    ' if code == 0 else 'FAILED'} {path}  {count} tests, {left_out} skipped, {seconds:.1f} s", flush=True)
        if code != 0:
            failed.append(path)
            print(text, flush=True)
            if os.environ.get("GITHUB_ACTIONS"):
                message = f"exit {code}\n{reasons(text)}".replace("%", "%25").replace("\r", "").replace("\n", "%0A")
                print(f"::error title={path} on {sys.platform}::{message}", flush=True)
    print(f"{len(files)} files, {total} tests, {skipped} skipped, {len(failed)} files failed" + (": " + ", ".join(failed) if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
