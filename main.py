#!/usr/bin/env python3
"""
go-issue-agent
==============
Agentic AI contributor for open-source Go projects.

Usage:
    python main.py --repo spf13/cobra --issue 2171
    python main.py --repo gin-gonic/gin --issue 3957 --output results/gin_3957

Environment variables (required / recommended):
    ANTHROPIC_API_KEY   Your Anthropic API key          (required)
    GITHUB_TOKEN        GitHub personal access token    (recommended — avoids rate limits)
"""

import argparse
import os
import sys


_APPROVED = {
    "gin-gonic/gin",
    "spf13/cobra",
    "go-playground/validator",
    "golangci/golangci-lint",
}


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="go-issue-agent",
        description="Agentic AI contributor for open-source Go projects",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--repo",   required=True,      help='e.g. "spf13/cobra"')
    parser.add_argument("--issue",  required=True, type=int, help="GitHub issue number")
    parser.add_argument("--output", default="output",   help="Output directory (default: ./output)")
    parser.add_argument("--github-token", default=None, help="GitHub token (or set GITHUB_TOKEN)")
    parser.add_argument("--quiet",  action="store_true", help="Suppress progress output")
    args = parser.parse_args()

    # ── Pre-flight checks ─────────────────────────────────────────────────────
    if not os.getenv("ANTHROPIC_API_KEY"):
        sys.exit(
            "ERROR: ANTHROPIC_API_KEY is not set.\n"
            "       export ANTHROPIC_API_KEY=sk-ant-..."
        )

    if args.repo not in _APPROVED:
        print(f"WARNING: '{args.repo}' is not in the approved list: {sorted(_APPROVED)}", file=sys.stderr)

    token = args.github_token or os.getenv("GITHUB_TOKEN")
    if not token:
        print("NOTE: No GITHUB_TOKEN set — unauthenticated requests have lower rate limits.", file=sys.stderr)

    # ── Run ───────────────────────────────────────────────────────────────────
    from agent.orchestrator import run

    try:
        result = run(
            repo=args.repo,
            issue_number=args.issue,
            github_token=token,
            output_dir=args.output,
            verbose=not args.quiet,
        )
    except KeyboardInterrupt:
        sys.exit("\nInterrupted.")
    except Exception as exc:
        import traceback
        traceback.print_exc()
        sys.exit(f"\nERROR: {exc}")

    # ── Print summary to stdout ───────────────────────────────────────────────
    sep = "─" * 60
    print(f"\n{sep}")
    print(f"PR TITLE:  {result['pr_title']}")
    print(sep)
    print(result["pr_body"])
    print(sep)
    print("\nDIFF (first 50 lines):")
    lines = result["diff"].splitlines()
    print("\n".join(lines[:50]))
    if len(lines) > 50:
        print(f"... ({len(lines) - 50} more lines — see {args.output}/changes.diff)")
    print(f"\nAll outputs written to: {args.output}/")


if __name__ == "__main__":
    main()
