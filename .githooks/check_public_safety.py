"""PreToolUse hook: block commits that would publish private values.

Scans lines added since HEAD, plus untracked files, because `git add` and
`git commit` often run in one command. Exit code 2 blocks the commit.
Matched values are never printed, only their location.
"""

import re
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

DUMMY_ACCOUNTS = {"123456789012", "111122223333", "000000000000"}
ALLOWED_EMAIL = re.compile(
    r"(?:^(?:git|noreply)@|@(?:[\w-]+\.)*example\.(?:com|org|net|jp)$|\.(?:example|test|invalid)$)",
    re.IGNORECASE,
)
ACCOUNT_ID = re.compile(r"arn:aws[\w-]*:[\w-]*:[\w-]*:(\d{12})\b|\b(\d{12})\.dkr\.ecr\.")
ACCESS_KEY = re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")
EMAIL = re.compile(r"[\w.%+-]+@(?:[\w-]+\.)+[A-Za-z]{2,}\b")
HUNK = re.compile(r"^@@ -\S+ \+(\d+)")


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-c", "core.quotepath=false", *args], cwd=repo, capture_output=True, check=True
    )
    return result.stdout.decode("utf-8", errors="replace")


def find_repo() -> Path:
    try:
        return Path(git(Path.cwd(), "rev-parse", "--show-toplevel").strip())
    except subprocess.CalledProcessError:
        return Path(__file__).resolve().parents[2]


def added_lines(repo: Path) -> Iterator[tuple[str, int, str]]:
    path, number = "", 0
    diff = git(repo, "diff", "HEAD", "--unified=0", "--no-color", "--no-ext-diff")
    for line in diff.split("\n"):
        if line.startswith("+++ b/"):
            path = line.removeprefix("+++ b/").rstrip("\t")
        elif match := HUNK.match(line):
            number = int(match.group(1))
        elif line.startswith("+"):
            yield path, number, line[1:]
            number += 1
    for name in filter(None, git(repo, "ls-files", "-oz", "--exclude-standard").split("\0")):
        if (repo / name).is_file():
            text = (repo / name).read_text(encoding="utf-8", errors="replace")
            for number, line in enumerate(text.split("\n"), start=1):
                yield name, number, line


def problems(line: str) -> Iterator[str]:
    if any((a or b) not in DUMMY_ACCOUNTS for a, b in ACCOUNT_ID.findall(line)):
        yield "AWS account ID (use 123456789012)"
    if ACCESS_KEY.search(line):
        yield "AWS access key ID"
    if any(not ALLOWED_EMAIL.search(email) for email in EMAIL.findall(line)):
        yield "email address (use user@example.com)"


def main() -> int:
    found = [
        f"{path}:{number}: {problem}"
        for path, number, line in added_lines(find_repo())
        for problem in problems(line)
    ]
    if not found:
        return 0
    print("Commit blocked: this repository is public. Remove these values:", file=sys.stderr)
    print("\n".join(found), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
