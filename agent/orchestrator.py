"""
Orchestrator — drives the full agent loop.

Steps:
  1. Fetch issue + comments from GitHub
  2. Build repository map (all Go files, no content fetching)
  3. Planner  → identify relevant files + describe fix
  4. Coder    → produce patched files + unified diff
  5. Validator → syntax / convention / go vet checks
  6. PR Writer → PR title + Markdown body
  7. Write all outputs to --output directory
"""

import json
from pathlib import Path
from typing import Optional

from agent.planner import plan_fix
from agent.coder import generate_diff
from agent.pr_writer import write_pr_summary
from tools.github_tools import fetch_issue, fetch_repo_tree
from tools.repo_map import build_repo_map
from tools.validator import validate_patch


def run(
    repo: str,
    issue_number: int,
    github_token: Optional[str] = None,
    output_dir: str = "output",
    verbose: bool = True,
) -> dict:
    log = _logger(verbose)
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    # ── 1. Issue ─────────────────────────────────────────────────────────────
    log("📋  Fetching issue...")
    issue = fetch_issue(repo, issue_number, github_token)
    log(f"    #{issue['number']}: {issue['title']}")
    _save(out / "issue.json", json.dumps(issue, indent=2))

    # ── 2. Repo map ───────────────────────────────────────────────────────────
    log("🗺   Building repository map...")
    tree = fetch_repo_tree(repo, github_token)
    repo_map = build_repo_map(tree)
    log(f"    {repo_map['stats']['go_files']} Go files indexed")
    _save(out / "repo_map.json", json.dumps(repo_map, indent=2))

    # ── 3. Plan ───────────────────────────────────────────────────────────────
    log("🧠  Planning fix...")
    plan = plan_fix(issue=issue, repo_map=repo_map, repo=repo, token=github_token)
    log(f"    Files identified: {plan.get('relevant_files', [])}")
    _save(out / "plan.json", json.dumps(plan, indent=2))

    # ── 4. Code ───────────────────────────────────────────────────────────────
    log("✍️   Generating diff...")
    diff_result = generate_diff(issue=issue, plan=plan, repo=repo, token=github_token)
    _save(out / "changes.diff", diff_result["diff"])
    _save(out / "changed_files.json", json.dumps(diff_result["files"], indent=2))
    log(f"    {len(diff_result['files'])} file(s) modified")

    # ── 5. Validate ───────────────────────────────────────────────────────────
    log("🔬  Validating patch...")
    validation = validate_patch(diff_result, plan, repo, github_token)
    _save(out / "validation.json", json.dumps(validation, indent=2))
    icon = "✅" if validation["passed"] else "⚠️ "
    log(f"    {icon} {validation['summary']}")

    # ── 6. PR summary ─────────────────────────────────────────────────────────
    log("📝  Writing PR summary...")
    pr = write_pr_summary(issue=issue, plan=plan, diff_result=diff_result, validation=validation)
    _save(out / "pr_title.txt", pr["title"])
    _save(out / "pr_body.md", pr["body"])
    log(f"    Title: {pr['title']}")

    # ── 7. Combined result ────────────────────────────────────────────────────
    result = {
        "issue": {"number": issue["number"], "title": issue["title"], "url": issue["url"]},
        "plan": plan,
        "diff": diff_result["diff"],
        "pr_title": pr["title"],
        "pr_body": pr["body"],
        "validation": validation,
    }
    _save(out / "result.json", json.dumps(result, indent=2))
    log(f"\n✨  Done — outputs in: {out.resolve()}")
    return result


def _save(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")


def _logger(verbose: bool):
    def log(msg: str):
        if verbose:
            print(msg)
    return log
