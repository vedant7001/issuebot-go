"""Unified diff helpers (git-compatible a/ b/ format)."""

import difflib


def make_unified_diff(original: str, patched: str, filename: str) -> str:
    """Return a unified diff that can be applied with `git apply` or `patch -p1`."""
    diff = difflib.unified_diff(
        original.splitlines(keepends=True),
        patched.splitlines(keepends=True),
        fromfile=f"a/{filename}",
        tofile=f"b/{filename}",
        lineterm="",
    )
    return "\n".join(diff)
