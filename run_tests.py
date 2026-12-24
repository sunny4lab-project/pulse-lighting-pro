"""Runs every test file in a process of its own, one after another, and says what failed.

    python run_tests.py [test_file.py ...]

One process per file: several Tk interpreters in one process can hang on macOS, and a crash in one file would hide the
rest. On GitHub each failing file also becomes an annotation, so its error can be read without opening the log."""
import glob
import os
import re
import subprocess
import sys
import time

LIMIT = 900         # seconds for one file


def run(path):
    began = time.time()
    try:
        done = subprocess.run([sys.executable, "-X", "faulthandler", "-m", "unittest", "-v", path[:-3]],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=LIMIT)
        code, output = done.returncode, done.stdout
    except subprocess.TimeoutExpired as late:
        code, output = "timeout", late.stdout or b""
    text = output.decode("utf-8", "replace")
    count = re.search(r"^Ran (\d+) test", text, re.M)
    skipped = re.search(r"skipped=(\d+)", text)
    return code, text, int(count.group(1)) if count else 0, int(skipped.group(1)) if skipped else 0, time.time() - began


def reasons(text, room=3500):
    """The failure reports without the list of passed tests."""
    at = text.find("=" * 70)
    return (text[at:] if at >= 0 else text)[:room]


def main():
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    files = sys.argv[1:] or sorted(glob.glob("test_*.py"))
    failed, total, skipped = [], 0, 0
    for path in files:
        code, text, count, left_out, seconds = run(path)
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
