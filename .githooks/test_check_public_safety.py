"""Tests for the pre-commit hook. Run: python3 .githooks/test_check_public_safety.py"""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parent

# Built from parts so that this file does not trip the hook itself.
REAL_ACCOUNT = "9876" + "54321098"
EMAIL = "taro" + "@" + "real-company.co.jp"
ACCESS_KEY = "AKIA" + "Z" * 16

# When git runs this file from a hook, it exports GIT_DIR and similar variables.
ENV = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}


class PreCommitTest(unittest.TestCase):
    """Every case makes a real commit, so the hook runs the way git runs it."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "t")
        self.git("config", "user.email", "t@example.com")
        self.write("README.md", "hello\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "init")
        self.git("config", "core.hooksPath", str(HOOKS))

    def git(self, *args: str) -> None:
        subprocess.run(["git", *args], cwd=self.repo, env=ENV, check=True)

    def write(self, name: str, text: str) -> None:
        (self.repo / name).write_text(text, encoding="utf-8")

    def commit(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", "commit", "-m", "change", *args],
            cwd=self.repo,
            env=ENV,
            capture_output=True,
            text=True,
        )

    def assert_blocked(self, value: str, location: str, *args: str) -> None:
        result = self.commit(*args)
        self.assertNotEqual(result.returncode, 0, "the commit was not blocked")
        self.assertIn(location, result.stderr)
        self.assertNotIn(value, result.stderr)

    def assert_allowed(self) -> None:
        result = self.commit()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_allows_clean_change(self) -> None:
        self.write("README.md", "hello world\n")
        self.git("add", "-A")
        self.assert_allowed()

    def test_blocks_file_created_and_committed_in_one_command(self) -> None:
        script = f"echo {EMAIL} > new.txt && git add new.txt && git commit -qm leak"
        result = subprocess.run(
            script, shell=True, cwd=self.repo, env=ENV, capture_output=True, text=True
        )
        self.assertNotEqual(result.returncode, 0, "the commit was not blocked")
        self.assertIn("new.txt:1", result.stderr)

    def test_blocks_email_in_file_with_japanese_name(self) -> None:
        self.write("メモ.md", f"contact {EMAIL}\n")
        self.git("add", "-A")
        self.assert_blocked(EMAIL, "メモ.md:1")

    def test_blocks_access_key(self) -> None:
        self.write("config.py", f"KEY = '{ACCESS_KEY}'\n")
        self.git("add", "-A")
        self.assert_blocked(ACCESS_KEY, "config.py:1")

    def test_blocks_change_committed_with_all_flag(self) -> None:
        self.write("README.md", f"hello\n{EMAIL}\n")
        self.assert_blocked(EMAIL, "README.md:2", "-a")

    def test_blocks_staged_value_removed_from_working_tree(self) -> None:
        self.write("README.md", f"{EMAIL}\n")
        self.git("add", "-A")
        self.write("README.md", "hello\n")
        self.assert_blocked(EMAIL, "README.md:1")

    def test_blocks_line_that_looks_like_a_diff_header(self) -> None:
        self.write("README.md", f"hello\n++ b/{EMAIL}\n")
        self.git("add", "-A")
        self.assert_blocked(EMAIL, "README.md:2")

    def test_blocks_real_account_id(self) -> None:
        for text in (
            f"arn:aws:sns:ap-northeast-1:{REAL_ACCOUNT}:topic",
            f"{REAL_ACCOUNT}.dkr.ecr.ap-northeast-1.amazonaws.com/app",
            f"https://sqs.ap-northeast-1.amazonaws.com/{REAL_ACCOUNT}/queue",
            f"arn:aws:s3:::logs-{REAL_ACCOUNT}-ap-northeast-1",
            f"s3://logs_{REAL_ACCOUNT}/key",
            f'"account_id": "{REAL_ACCOUNT}"',
        ):
            with self.subTest(text=text.replace(REAL_ACCOUNT, "<id>")):
                self.write("README.md", f"{text}\n")
                self.git("add", "-A")
                self.assert_blocked(REAL_ACCOUNT, "README.md:1")

    def test_allows_dummy_and_lookalike_values(self) -> None:
        for text in (
            "arn:aws:iam::123456789012:role/x",
            '"account_id": "111122223333"',
            "arn:aws:iam::999999999999:role/x",
            "user@example.com",
            "noreply@anthropic.com",
            "git@github.com:o/r.git",
            "icon@2x.png",
            "incident-202612300152",
            "00000000-0000-4000-8000-000000000017",
            "0." + REAL_ACCOUNT,
        ):
            with self.subTest(text=text):
                self.write("README.md", f"{text}\n")
                self.git("add", "-A")
                self.assert_allowed()

    def test_ignores_files_that_are_not_staged(self) -> None:
        self.write("scratch.txt", f"{EMAIL}\n")
        self.write("README.md", "hello world\n")
        self.git("add", "README.md")
        self.assert_allowed()

    def test_ignores_removed_lines(self) -> None:
        self.git("config", "core.hooksPath", "/dev/null")
        self.write("old.md", f"{EMAIL}\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "add")
        self.git("config", "core.hooksPath", str(HOOKS))
        self.write("old.md", "removed\n")
        self.git("add", "-A")
        self.assert_allowed()


if __name__ == "__main__":
    unittest.main()
