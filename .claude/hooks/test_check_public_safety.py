"""Tests for check_public_safety. Run: python3 .claude/hooks/test_check_public_safety.py"""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).with_name("check_public_safety.py")

# Built from parts so that this file does not trip the hook itself.
REAL_ACCOUNT = "9876" + "54321098"
EMAIL = "taro" + "@" + "real-company.co.jp"
ACCESS_KEY = "AKIA" + "Z" * 16


class CheckPublicSafetyTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.git("init", "-q")
        self.write("README.md", "hello\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "init")

    def git(self, *args: str) -> None:
        identity = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run(["git", *identity, *args], cwd=self.repo, check=True)

    def write(self, name: str, text: str) -> None:
        (self.repo / name).write_text(text, encoding="utf-8")

    def run_hook(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(HOOK)], cwd=self.repo, input="{}", capture_output=True, text=True
        )

    def assert_blocked(self, value: str) -> None:
        result = self.run_hook()
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertNotIn(value, result.stderr)

    def assert_allowed(self) -> None:
        result = self.run_hook()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_allows_clean_change(self) -> None:
        self.write("README.md", "hello world\n")
        self.assert_allowed()

    def test_blocks_real_account_id_in_arn(self) -> None:
        self.write("README.md", f"arn:aws:sns:ap-northeast-1:{REAL_ACCOUNT}:topic\n")
        self.assert_blocked(REAL_ACCOUNT)

    def test_blocks_email_in_new_untracked_file(self) -> None:
        self.write("メモ.md", f"contact {EMAIL}\n")
        self.assert_blocked(EMAIL)

    def test_blocks_staged_access_key(self) -> None:
        self.write("config.py", f"KEY = '{ACCESS_KEY}'\n")
        self.git("add", "-A")
        self.assert_blocked(ACCESS_KEY)

    def test_allows_dummy_values(self) -> None:
        self.write(
            "README.md",
            "arn:aws:iam::123456789012:role/x\nuser@example.com\n"
            "noreply@anthropic.com\ngit@github.com:o/r.git\n",
        )
        self.assert_allowed()

    def test_ignores_removed_lines(self) -> None:
        self.write("old.md", f"{EMAIL}\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "add")
        self.write("old.md", "removed\n")
        self.assert_allowed()


if __name__ == "__main__":
    unittest.main()
