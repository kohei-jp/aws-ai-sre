"""Git pre-commit check: block commits that would publish private values.

Scans only the lines being committed. Matched values are never printed, only
their location. Enable with `git config core.hooksPath .githooks`.
"""

import re
import subprocess
import sys
from collections.abc import Iterator

DUMMY_ACCOUNTS = {"123456789012", "111122223333", "444455556666"}
# 12 digits on their own, but not a decimal fraction or the last part of a UUID.
ACCOUNT_ID = re.compile(r"(?<![0-9A-Za-z.])(?<![0-9a-f]{4}-[0-9a-f]{4}-)(\d{12})(?![0-9A-Za-z])")
TIMESTAMP = re.compile(r"20\d\d(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])(?:[01]\d|2[0-3])[0-5]\d")
ACCESS_KEY = re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")
EMAIL = re.compile(r"[\w.%+-]+@(?:[\w-]+\.)+[A-Za-z]{2,}\b")
ALLOWED_EMAIL = re.compile(
    r"^(?:git|noreply)@"
    r"|@(?:[\w-]+\.)*example\.(?:com|org|net|jp)$"
    r"|\.(?:example|test|invalid)$"
    r"|@\dx\.(?:png|jpe?g|webp|gif|svg)$",
    re.IGNORECASE,
)
HUNK = re.compile(r"^@@ -\S+ \+(\d+)")


def staged_diff() -> str:
    command = ["git", "-c", "core.quotepath=false", "diff", "--cached", "--unified=0"]
    command += ["--no-color", "--no-ext-diff", "--src-prefix=a/", "--dst-prefix=b/"]
    result = subprocess.run(command, capture_output=True, check=True)
    return result.stdout.decode("utf-8", errors="replace")


def added_lines(diff: str) -> Iterator[tuple[str, int, str]]:
    path, number, in_header = "", 0, True
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            in_header = True
        elif match := HUNK.match(line):
            number, in_header = int(match.group(1)), False
        elif in_header:
            if line.startswith("+++ b/"):
                path = line.removeprefix("+++ b/").rstrip("\t")
        elif line.startswith("+"):
            yield path, number, line[1:]
            number += 1


def is_real_account(digits: str) -> bool:
    is_dummy = digits in DUMMY_ACCOUNTS or len(set(digits)) == 1
    return not is_dummy and not TIMESTAMP.fullmatch(digits)


def problems(line: str) -> Iterator[str]:
    if any(is_real_account(digits) for digits in ACCOUNT_ID.findall(line)):
        yield "possible AWS account ID (use 123456789012)"
    if ACCESS_KEY.search(line):
        yield "AWS access key ID"
    if any(not ALLOWED_EMAIL.search(email) for email in EMAIL.findall(line)):
        yield "email address (use user@example.com)"


def main() -> int:
    found = [
        f"{path}:{number}: {problem}"
        for path, number, line in added_lines(staged_diff())
        for problem in problems(line)
    ]
    if not found:
        return 0
    print("Commit blocked: this repository is public. Remove these values:", file=sys.stderr)
    print("\n".join(found), file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
