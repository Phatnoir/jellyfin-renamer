"""
CLI tests that run the real `python -m renamer` entry point in a subprocess.
"""

import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def run_cli(*args: str, encoding: str) -> subprocess.CompletedProcess:
    """Run the CLI with stdout piped and forced to the given encoding."""
    env = {**os.environ, "PYTHONIOENCODING": encoding}
    return subprocess.run(
        [sys.executable, "-m", "renamer", *args],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
    )


class TestRedirectedOutput:
    """
    Regression: redirecting output on Windows (`rename ... > log.txt`) crashed
    with UnicodeEncodeError, because the "→" in rename lines can't be encoded
    in cp1252. Forcing cp1252 reproduces it on any platform.
    """

    def test_rename_arrow_survives_cp1252_stdout(self, tmp_path):
        show_dir = tmp_path / "Show (2020)"
        show_dir.mkdir()
        (show_dir / "Show.S01E01.Pilot.1080p.mkv").touch()

        result = run_cli("--dry-run", str(show_dir), encoding="cp1252")

        assert result.returncode == 0, result.stderr.decode(errors="replace")
        output = result.stdout.decode("utf-8")
        assert "Show.S01E01.Pilot.1080p.mkv → Show - S01E01 - Pilot.mkv" in output
