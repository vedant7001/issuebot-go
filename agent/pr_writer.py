"""
PR Writer agent.

Produces a polished PR title and Markdown body that matches
the conventions of the target repo.
"""

import json
from typing import Optional

from tools.llm import call_claude

_SYSTEM = """\
You are a senior open-source contributor writing a clear, professional pull request.
Respond with a single JSON object and nothing else. No markdown fences."""

_PROMPT = """\
# Repository: {repo}

## Issue being fixed
#{number}: {title}

{body}

## Fix applied
{explanation}

## Files changed
{files}

## Validation
{validation}

Write a pull request. Return exactly:
{{
  "title": "<concise title under 60 chars, no issue number prefix>",
  "body": "<full PR body in Markdown>"
}}

The body must include these ## sections:
- Summary       (2-4 sentences: what and why)
- Related Issue (exactly: "Closes #{number}")
- Changes       (bullet list of specific code changes)
- Testing       (how to verify the fix)
- Notes         (caveats or follow-up; omit section entirely if nothing to add)

Tone: direct, professional, no fluff.
"""


def write_pr_summary(
    issue: dict,
    plan: dict,
    diff_result: dict,
    validation: dict,
) -> dict:
    files = ", ".join(diff_result.get("files", {}).keys()) or "none"
    prompt = _PROMPT.format(
        repo=issue.get("repo", ""),
        number=issue["number"],
        title=issue["title"],
        body=(issue.get("body") or "")[:600],
        explanation=diff_result.get("explanation", ""),
        files=files,
        validation=validation.get("summary", "not run"),
    )

    raw = call_claude(_SYSTEM, prompt, max_tokens=1500)
    result = _parse(raw)

    return {
        "title": result.get("title", f"fix: {issue['title'][:55]}"),
        "body": result.get("body", "(generation failed — see pr_body.md)"),
    }


def _parse(raw: str) -> dict:
    text = raw.strip().lstrip("```json").lstrip("```").rstrip("```").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"title": "", "body": raw}
