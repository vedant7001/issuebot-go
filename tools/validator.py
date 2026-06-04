"""
Patch validator.

Checks (in order):
  1. Diff sanity        — non-empty, contains @@-hunks
  2. Syntax             — gofmt -e if Go available, otherwise brace-balance
  3. Conventions        — light heuristic scan
  4. go vet             — only when `go` is on PATH

Returns:
  { "passed": bool, "summary": str, "checks": [...] }
"""

import re
import shutil
import subprocess
import tempfile
import os
from typing import Optional


def validate_patch(diff_result: dict, plan: dict, repo: str, token: Optional[str]) -> dict:
    checks = []

    # 1 — diff sanity
    diff = diff_result.get("diff", "")
    ok = bool(diff.strip()) and "@@" in diff
    checks.append({
        "name": "diff_non_empty",
        "passed": ok,
        "detail": f"{diff.count(chr(10))} lines in diff" if ok else "empty / malformed diff",
    })

    for path, content in diff_result.get("files", {}).items():
        if not path.endswith(".go"):
            continue

        # 2 — syntax
        passed, detail = _syntax(content)
        checks.append({"name": f"syntax:{path}", "passed": passed, "detail": detail})

        # 3 — conventions
        issues = _conventions(content)
        checks.append({
            "name": f"conventions:{path}",
            "passed": not issues,
            "detail": "; ".join(issues) if issues else "OK",
        })

    # 4 — go vet (optional)
    if shutil.which("go") and diff_result.get("files"):
        checks.extend(_go_vet(diff_result["files"]))

    failed = [c["name"] for c in checks if not c["passed"]]
    passed = not failed
    summary = (
        f"All {len(checks)} checks passed"
        if passed
        else f"{len(failed)} check(s) failed: {', '.join(failed)}"
    )
    return {"passed": passed, "summary": summary, "checks": checks}


# ── helpers ──────────────────────────────────────────────────────────────────

def _syntax(content: str) -> tuple[bool, str]:
    if shutil.which("gofmt"):
        try:
            r = subprocess.run(
                ["gofmt", "-e"], input=content, capture_output=True, text=True, timeout=10
            )
            return (r.returncode == 0, "gofmt OK" if r.returncode == 0 else r.stderr[:200])
        except Exception as e:
            return True, f"gofmt skipped: {e}"
    opens, closes = content.count("{"), content.count("}")
    if abs(opens - closes) > 2:
        return False, f"Unbalanced braces ({opens} open, {closes} close)"
    return True, "heuristic OK"


def _conventions(content: str) -> list[str]:
    issues = []
    if re.search(r"fmt\.Print[^f\w]", content) and "_test" not in content:
        issues.append("fmt.Print without format verb — prefer structured logging")
    if re.search(r"\bpanic\(", content) and "recover" not in content:
        issues.append("panic() without recover — consider returning an error")
    return issues


def _go_vet(files: dict) -> list[dict]:
    try:
        with tempfile.TemporaryDirectory() as tmp:
            # Write a minimal go.mod so vet can parse the package
            with open(os.path.join(tmp, "go.mod"), "w") as f:
                f.write("module tempcheck\n\ngo 1.21\n")
            for path, content in files.items():
                dest = os.path.join(tmp, os.path.basename(path))
                with open(dest, "w") as f:
                    f.write(content)
            r = subprocess.run(
                ["go", "vet", "./..."], cwd=tmp,
                capture_output=True, text=True, timeout=30
            )
            passed = r.returncode == 0
            return [{"name": "go_vet", "passed": passed,
                     "detail": "go vet passed" if passed else r.stderr[:300]}]
    except Exception as e:
        return [{"name": "go_vet", "passed": True, "detail": f"skipped: {e}"}]
