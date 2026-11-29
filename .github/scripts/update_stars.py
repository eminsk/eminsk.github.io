#!/usr/bin/env python3
"""Synchronize GitHub repository star counts and public repo totals into index.html & stats.json."""

from __future__ import annotations

import json
import os
import re
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

OWNER = "eminsk"
ROOT = Path(__file__).resolve().parents[2]
INDEX_HTML = ROOT / "index.html"
STATS_JSON = ROOT / "stats.json"


def _fetch_json(url: str) -> Any:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "eminsk-stars-sync",
    }
    token = (os.environ.get("GITHUB_TOKEN") or "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_github_stats(owner: str = OWNER) -> Dict[str, Any]:
    """Fetch public_repos, total stargazers, and per-repo star counts cleanly."""
    user_data = _fetch_json(f"https://api.github.com/users/{owner}")
    repos: List[Dict[str, Any]] = []
    page = 1
    while page <= 10:
        batch = _fetch_json(f"https://api.github.com/users/{owner}/repos?per_page=100&page={page}")
        if not isinstance(batch, list) or not batch:
            break
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1

    repo_stars: Dict[str, int] = {
        str(r["name"]): int(r.get("stargazers_count") or 0)
        for r in repos
        if isinstance(r, dict) and r.get("name")
    }
    total_stars = sum(repo_stars.values())
    public_repos = int(user_data.get("public_repos") or len(repos))
    return {
        "repos": public_repos,
        "stars": total_stars,
        "repoStars": dict(sorted(repo_stars.items())),
    }


def apply_stats_to_files(stats: Dict[str, Any]) -> bool:
    """Update static HTML metrics, JS defaults, card star badges, and stats.json. Return True if anything changed."""
    repos = int(stats["repos"])
    stars = int(stats["stars"])
    repo_stars: Dict[str, int] = stats["repoStars"]

    html = INDEX_HTML.read_text(encoding="utf-8")
    new_html = re.sub(
        r'(<div class="metric-val" id="metric-repos">)\d+(</div>)',
        rf"\g<1>{repos}\g<2>",
        html,
    )
    new_html = re.sub(
        r'(<div class="metric-val" id="metric-stars">)\d+\+?(</div>)',
        rf"\g<1>{stars}+\g<2>",
        new_html,
    )
    new_html = re.sub(r"(const DEFAULT_REPOS = )\d+;", rf"\g<1>{repos};", new_html)
    new_html = re.sub(r"(const DEFAULT_STARS = )\d+;", rf"\g<1>{stars};", new_html)

    def _replace_badge(match: re.Match[str]) -> str:
        prefix, repo_name, suffix = match.group(1), match.group(2), match.group(3)
        old_num = match.group(4)
        new_num = str(repo_stars[repo_name]) if repo_name in repo_stars else old_num
        return f'{prefix}{repo_name}{suffix}{new_num}</span>'

    new_html = re.sub(
        r'(<span class="repo-star-badge" data-repo=")([^"]+)(">[^<]*<span class="star-num">)(\d+)</span>',
        _replace_badge,
        new_html,
    )

    changed = False
    if new_html != html:
        INDEX_HTML.write_text(new_html, encoding="utf-8")
        changed = True

    new_stats_text = json.dumps(stats, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    old_stats_text = STATS_JSON.read_text(encoding="utf-8") if STATS_JSON.exists() else ""
    if new_stats_text != old_stats_text:
        STATS_JSON.write_text(new_stats_text, encoding="utf-8")
        changed = True

    return changed


def main() -> int:
    stats = fetch_github_stats(OWNER)
    changed = apply_stats_to_files(stats)
    print(
        f"GitHub stats for {OWNER}: repos={stats['repos']}, stars={stats['stars']} "
        f"(changed={changed})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
