"""Reject credential-like material in outgoing Git content without printing its value."""

import argparse
import re
import subprocess
from pathlib import Path, PurePosixPath

_TOKEN = re.compile(
    rb"(?:nvapi-[A-Za-z0-9_-]{20,}|fai_[A-Za-z0-9_-]{20,}|"
    rb"ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
    rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)"
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Scan staged or tracked Git blobs for credentials")
    parser.add_argument("--tracked", action="store_true", help="Scan every tracked worktree file")
    arguments = parser.parse_args()
    command = (
        ["git", "ls-files", "-z"]
        if arguments.tracked
        else ["git", "diff", "--cached", "--name-only", "--diff-filter=ACM", "-z"]
    )
    names = subprocess.check_output(command).decode().split("\x00")
    findings, checked = [], 0
    for name in filter(None, names):
        path = PurePosixPath(name)
        if any(part.startswith(".env") and part != ".env.example" for part in path.parts):
            findings.append(name + ": private environment file")
            continue
        payload = (
            Path(name).read_bytes()
            if arguments.tracked
            else subprocess.check_output(["git", "show", ":" + name])
        )
        if _TOKEN.search(payload):
            findings.append(name + ": credential-like content")
        checked += 1
    if findings:
        print("Credential check failed; values are deliberately not printed:")
        for finding in findings:
            print("- " + finding)
        return 1
    print(f"Credential check passed for {checked} Git files; no secret values printed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
