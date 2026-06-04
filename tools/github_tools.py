"""
GitHub REST API helpers.

All functions accept an optional token; falls back to GITHUB_TOKEN env var.
Responses are cached in-process to avoid redundant API calls.
"""

import base64
import os
import time
from typing import Optional

import requests

_BASE = "https://api.github.com"
_CACHE: dict[str, object] = {}


def _headers(token: Optional[str] = None) -> dict:
    tok = token or os.getenv("GITHUB_TOKEN")
    h = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if tok:
        h["Authorization"] = f"Bearer {tok}"
    return h


def _get(url: str, token: Optional[str] = None):
    if url in _CACHE:
        return _CACHE[url]
    for attempt in range(3):
        try:
            r = requests.get(url, headers=_headers(token), timeout=20)
            if r.status_code == 403 and "rate limit" in r.text.lower():
                time.sleep(5 * (attempt + 1))
                continue
            r.raise_for_status()
            data = r.json()
            _CACHE[url] = data
            return data
        except requests.RequestException as exc:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)
    return None


# ── Public API ────────────────────────────────────────────────────────────────

def fetch_issue(repo: str, number: int, token: Optional[str] = None) -> dict:
    """Fetch an issue plus its first 10 comments."""
    data = _get(f"{_BASE}/repos/{repo}/issues/{number}", token)
    if not data:
        raise ValueError(f"Issue {repo}#{number} not found")

    comments = []
    if data.get("comments", 0) > 0:
        raw = _get(data["comments_url"] + "?per_page=10", token) or []
        comments = [{"author": c["user"]["login"], "body": c["body"]} for c in raw]

    return {
        "number": data["number"],
        "title": data["title"],
        "body": data.get("body") or "",
        "labels": [lb["name"] for lb in data.get("labels", [])],
        "state": data["state"],
        "comments": comments,
        "url": data["html_url"],
        "repo": repo,
    }


def fetch_repo_tree(repo: str, token: Optional[str] = None) -> list[dict]:
    """Return the full recursive file tree for the repo's default branch."""
    repo_data = _get(f"{_BASE}/repos/{repo}", token) or {}
    branch = repo_data.get("default_branch", "main")
    branch_data = _get(f"{_BASE}/repos/{repo}/branches/{branch}", token) or {}
    sha = branch_data.get("commit", {}).get("sha", "HEAD")
    tree_data = _get(f"{_BASE}/repos/{repo}/git/trees/{sha}?recursive=1", token) or {}
    return tree_data.get("tree", [])


def fetch_file_content(repo: str, path: str, token: Optional[str] = None) -> Optional[str]:
    """Fetch and decode a single file's content."""
    data = _get(f"{_BASE}/repos/{repo}/contents/{path}", token)
    if not data or not isinstance(data, dict):
        return None
    if data.get("encoding") == "base64":
        try:
            return base64.b64decode(data["content"]).decode("utf-8", errors="replace")
        except Exception:
            return None
    return data.get("content") or None
