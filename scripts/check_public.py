"""Check public GitHub metadata anonymously and compare the published main revision."""
from datetime import datetime, timedelta, timezone
import subprocess

import httpx

REPO = "Mayankverma210405/twiggy-genie"
IST = timezone(timedelta(hours=5, minutes=30))
UNLOCK = datetime(2026, 12, 21, tzinfo=IST)


def verify(meta, sha, head):
    if meta["full_name"].casefold() != REPO.casefold() or meta["private"]:
        raise SystemExit("Unexpected repository or visibility")
    created = datetime.fromisoformat(meta["created_at"]).astimezone(IST)
    if created <= UNLOCK:
        raise SystemExit(f"Review repository creation time {created.isoformat()} against the brief")
    if sha != head:
        raise SystemExit("The public main revision differs from local HEAD. Check the push before testing Vercel.")
    print("PASS public repo", REPO, "created", created.isoformat(), "main", sha[:12])


def main():
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    base = f"https://api.github.com/repos/{REPO}"
    try:
        with httpx.Client(timeout=20, trust_env=False) as api:
            meta = api.get(base).raise_for_status().json()
            sha = api.get(base + "/commits/main").raise_for_status().json()["sha"]
            verify(meta, sha, head)
    except httpx.HTTPStatusError as exc:
        raise SystemExit(f"GitHub HTTP {exc.response.status_code}. Visibility and revision unverified.") from None
    except httpx.HTTPError as exc:
        raise SystemExit(f"GitHub {type(exc).__name__}. Visibility and revision unverified.") from None


if __name__ == "__main__":
    main()
