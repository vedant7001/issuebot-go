"""
Repository map builder.

Produces a structured catalogue of every Go file in the repo from the
GitHub tree response — no file content fetching needed.
"""

import re

_SKIP = ("vendor/", ".git/", "node_modules/", "testdata/")

_DESCRIPTIONS = [
    (re.compile(r"context"),           "context / request lifecycle"),
    (re.compile(r"router|tree|trie"),  "router / URL matching"),
    (re.compile(r"middleware"),        "middleware"),
    (re.compile(r"render|template"),   "response rendering"),
    (re.compile(r"bind|form"),         "request binding"),
    (re.compile(r"valid"),             "validation"),
    (re.compile(r"error|recover"),     "error handling"),
    (re.compile(r"util|helper"),       "utilities"),
    (re.compile(r"logger|log"),        "logging"),
    (re.compile(r"auth|token|jwt"),    "authentication"),
    (re.compile(r"config|option"),     "configuration"),
    (re.compile(r"cmd|main"),          "CLI / entry point"),
    (re.compile(r"doc|example"),       "documentation / examples"),
    (re.compile(r"complet"),           "shell completions"),
    (re.compile(r"command"),           "command definition"),
    (re.compile(r"flag"),              "flag parsing"),
]


def build_repo_map(tree: list[dict]) -> dict:
    go_files = []
    total = 0
    for entry in tree:
        if entry.get("type") != "blob":
            continue
        path: str = entry.get("path", "")
        total += 1
        if not path.endswith(".go"):
            continue
        if any(path.startswith(p) for p in _SKIP):
            continue
        go_files.append({
            "path": path,
            "package": _pkg(path),
            "description": _desc(path),
            "is_test": path.endswith("_test.go"),
            "size": entry.get("size", 0),
        })

    return {
        "files": go_files,
        "stats": {
            "total_files": total,
            "go_files": len(go_files),
            "test_files": sum(1 for f in go_files if f["is_test"]),
        },
        "packages": sorted({f["package"] for f in go_files if f["package"]}),
    }


def _pkg(path: str) -> str:
    parts = path.split("/")
    return parts[-2].lower() if len(parts) > 1 else parts[0].replace(".go", "")


def _desc(path: str) -> str:
    lower = path.lower()
    for pattern, label in _DESCRIPTIONS:
        if pattern.search(lower):
            return label
    return path.split("/")[-1].replace("_test.go", "").replace(".go", "").replace("_", " ")
