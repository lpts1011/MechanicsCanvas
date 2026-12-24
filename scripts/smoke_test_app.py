"""Check that a built MechanicsCanvas app solves, draws and exports, and that it keeps running.

    QT_QPA_PLATFORM=offscreen python scripts/smoke_test_app.py dist/MechanicsCanvas/<name>.exe

A packaged app that is missing a library or a data file may exit at once, or open and then
fail at the first picture. So the app first runs its own test on the examples; after that it
has to start in the ordinary way and stay alive for a few seconds.
"""

from __future__ import annotations

import subprocess
import sys

SELF_TEST_SECONDS = 120.0
STARTUP_SECONDS = 8.0


def solves_and_draws(binary: str) -> bool:
    # A Windows app without a console prints nothing, so the exit code decides.
    try:
        found = subprocess.run(
            [binary, "--self-test"], capture_output=True, text=True, timeout=SELF_TEST_SECONDS
        )
    except subprocess.TimeoutExpired:
        print(f"FAILED: the self-test of {binary} took more than {SELF_TEST_SECONDS:g} s")
        return False
    print(found.stdout + found.stderr)
    if found.returncode:
        print(f"FAILED: the self-test of {binary} ended with code {found.returncode}")
    return found.returncode == 0


def keeps_running(binary: str) -> bool:
    process = subprocess.Popen(
        [binary], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    try:
        output, _ = process.communicate(timeout=STARTUP_SECONDS)
    except subprocess.TimeoutExpired:
        process.kill()
        process.communicate()
        print(f"OK: {binary} was still running after {STARTUP_SECONDS:g} s")
        return True
    print(output)
    print(f"FAILED: {binary} exited early with code {process.returncode}")
    return False


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    return 0 if solves_and_draws(sys.argv[1]) and keeps_running(sys.argv[1]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
