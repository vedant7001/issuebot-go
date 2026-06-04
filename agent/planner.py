"""
Planner agent.

Input:  GitHub issue + compact repo map
Output: JSON plan — relevant files, problem summary, fix approach, criteria
"""

import json
from typing import Optional

from tools.github_tools import fetch_file_content
from tools.llm import call_claude

_SYSTEM = """\
You are a senior Go engineer and open-source maintainer.
Analyse a GitHub issue and produce a focused repair plan — reasoning only, no code.
Respond with a single JSON object and nothing else. No markdown fences."""

_PROMPT = """\
# Repository: {repo}
# Issue #{number}: {title}

{body}

## Labels: {labels}

## Issue comments
{comments}

## Repository map (Go files)
{map_text}

## Task
Respond with exactly this JSON:
{{
  "problem_summary": "<1-3 sentences on the root cause>",
  "relevant_files": ["<path/to/file.go>", ...],
  "fix_approach": "<numbered step-by-step plan — no code>",
  "acceptance_criteria": ["<testable criterion>", ...],
  "risk_notes": "<anything the implementer should watch for, or null>"
}}

Rules:
- relevant_files must be real paths from the repository map above.
- Prefer the smallest possible change. Do not refactor unrelated code.
- If the issue is ambiguous, choose the most conservative interpretation.
"""


def plan_fix(issue: dict, repo_map: dict, repo: str, token: Optional[str] = None) -> dict:
    map_text = _format_map(repo_map)
    comments_text = "\n".join(
        f"  [{c['author']}]: {c['body'][:200]}" for c in issue.get("comments", [])
    ) or "  (none)"

    prompt = _PROMPT.format(
        repo=repo,
        number=issue["number"],
        title=issue["title"],
        body=(issue.get("body") or "(no description)")[:1500],
        labels=", ".join(issue.get("labels", [])) or "none",
        comments=comments_text,
        map_text=map_text,
    )

    raw = call_claude(_SYSTEM, prompt, max_tokens=1500)
    plan = _parse(raw)

    # Attach up to 6 file previews (first 150 lines) for the Coder
    plan["file_snippets"] = {}
    for path in plan.get("relevant_files", [])[:6]:
        content = fetch_file_content(repo, path, token)
        if content:
            plan["file_snippets"][path] = "\n".join(content.splitlines()[:150])

    return plan


def _format_map(repo_map: dict) -> str:
    lines = []
    for f in repo_map.get("files", []):
        tag = " [test]" if f["is_test"] else ""
        lines.append(f"  {f['path']}{tag}  [{f['package']}]  — {f['description']}")
    return "\n".join(lines) or "(empty)"


def _parse(raw: str) -> dict:
    text = raw.strip().lstrip("```json").lstrip("```").rstrip("```").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {
            "problem_summary": raw[:300],
            "relevant_files": [],
            "fix_approach": raw,
            "acceptance_criteria": [],
            "risk_notes": "JSON parse error — check plan.json",
        }
