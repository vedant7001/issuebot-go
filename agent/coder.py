"""
Coder agent.

For each file in the plan, makes one focused LLM call and asks for the
complete patched file.  Separate calls keep context clean and token usage low.
"""

import json
from typing import Optional

from tools.github_tools import fetch_file_content
from tools.diff_utils import make_unified_diff
from tools.llm import call_claude

_SYSTEM = """\
You are an expert Go engineer making a minimal, production-quality fix.
Follow the project's existing code style exactly.
Respond with a single JSON object and nothing else. No markdown fences."""

_PROMPT = """\
# Issue #{number}: {title}

## Fix plan
{approach}

## Acceptance criteria
{criteria}

## File to patch: {path}
```go
{content}
```

Return exactly:
{{
  "new_content": "<complete file after the fix — no truncation>",
  "change_summary": "<1-2 sentences describing the change>"
}}

Rules:
- new_content must be the FULL file, not snippets or diffs.
- Make only the changes needed to satisfy the plan. Touch nothing else.
- Preserve all existing comments, blank lines, and formatting.
- If the file needs no changes, return the original content unchanged.
"""


def generate_diff(
    issue: dict,
    plan: dict,
    repo: str,
    token: Optional[str] = None,
) -> dict:
    diff_parts: list[str] = []
    new_files: dict[str, str] = {}
    summaries: list[str] = []

    criteria = "\n".join(f"- {c}" for c in plan.get("acceptance_criteria", [])) or "- (see issue)"

    for path in plan.get("relevant_files", []):
        # Prefer a fresh full fetch; fall back to the snippet cached by Planner
        original = fetch_file_content(repo, path, token) or plan.get("file_snippets", {}).get(path, "")
        if not original:
            continue

        prompt = _PROMPT.format(
            number=issue["number"],
            title=issue["title"],
            approach=plan.get("fix_approach", ""),
            criteria=criteria,
            path=path,
            content=original[:6000],   # cap to stay under token limit
        )

        raw = call_claude(_SYSTEM, prompt, max_tokens=4096)
        result = _parse(raw)

        patched = result.get("new_content", "").strip()
        summary = result.get("change_summary", "")

        if not patched or patched == original.strip():
            continue   # no change needed for this file

        diff_chunk = make_unified_diff(original, patched, path)
        if diff_chunk.strip():
            diff_parts.append(diff_chunk)
            new_files[path] = patched
            if summary:
                summaries.append(f"{path}: {summary}")

    full_diff = "\n".join(diff_parts) or "# No changes generated.\n"

    return {
        "diff": full_diff,
        "files": new_files,
        "explanation": " | ".join(summaries) if summaries else "See diff",
    }


def _parse(raw: str) -> dict:
    text = raw.strip().lstrip("```json").lstrip("```").rstrip("```").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"new_content": "", "change_summary": "JSON parse error"}
