"""Offline, read-only checks of the branch about to be published. No secret values printed."""
from datetime import datetime, timedelta, timezone
from pathlib import PurePosixPath
import re
import subprocess


def git(*args):
    return subprocess.check_output(["git", *args])


REQUIRED = {
    "README.md", "ARCHITECTURE.md", ".env.example", "scripts/eval_dialogue.py",
    "docs/evaluation.json", "backend/mcp_server.py", "frontend/src/useVoice.ts",
    "scripts/smoke_stream.py", "scripts/check_deployment.py",
}
# Common accidental key formats. A pass cannot certify the absence of secrets.
CREDENTIAL = re.compile(
    rb"postgres(?:ql)?://[^/\s:@]+:[^\s@]+@|gsk_[\w-]{20,}|gh[pousr]_[\w-]{25,}|"
    rb"github_pat_[\w-]{20,}|sk-[\w-]{24,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|AKIA[A-Z0-9]{16}"
)


def check():
    if git("status", "--porcelain"):
        raise SystemExit("Review uncommitted files with git status. Check the final commit before pushing.")
    files = set(git("ls-tree", "-r", "--name-only", "HEAD").decode().splitlines())
    missing = REQUIRED - files
    if missing:
        raise SystemExit("Missing in HEAD: " + ", ".join(sorted(missing)))
    flagged = set()
    scanned = set()
    for line in git("rev-list", "--objects", "HEAD").splitlines():
        oid, _, name = line.partition(b" ")
        if not name:
            continue
        path = PurePosixPath(name.decode(errors="replace"))
        if git("cat-file", "-t", oid).strip() != b"blob":
            continue
        scanned.add(oid)
        if ((path.name == ".env" or path.name.startswith(".env.")) and path.name != ".env.example"
                or path.suffix in {".pem", ".key"} or CREDENTIAL.search(git("cat-file", "blob", oid))):
            flagged.add(str(path))
    # Check historical paths as well, including renamed copies of an existing blob.
    for name in git("log", "--format=", "--name-only", "--no-renames", "HEAD").decode().splitlines():
        path = PurePosixPath(name)
        if (path.name == ".env" or path.name.startswith(".env.")) and path.name != ".env.example":
            flagged.add(name)
    if flagged:
        raise SystemExit("Review possible credential files before publishing: " + ", ".join(sorted(flagged)))
    ist = timezone(timedelta(hours=5, minutes=30))
    dates = {datetime.fromtimestamp(int(t), ist).date().isoformat()
             for t in git("log", "--format=%at", "HEAD").splitlines()}
    print("HEAD", git("rev-parse", "--short", "HEAD").decode().strip())
    print("Commit author dates (IST)", ", ".join(sorted(dates)))
    print(f"PASS required paths. No common credential patterns found in {len(scanned)} reachable blobs.")
    print("Review your changes manually too. This check does not establish repository visibility or creation time.")


if __name__ == "__main__":
    check()
