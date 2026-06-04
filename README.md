# go-issue-agent

> An agentic AI platform that reads a GitHub issue from an open-source Go project and produces a production-quality code fix — including a unified diff and a pull-request summary — with no human in the loop.

---

## Demo

```
$ python main.py --repo spf13/cobra --issue 2171

📋  Fetching issue...
    #2171: Command.SetOutput deprecation comment not detected by pkg.go.dev
🗺   Building repository map...
    42 Go files indexed
🧠  Planning fix...
    Files identified: ['command.go']
✍️   Generating diff...
    1 file(s) modified
🔬  Validating patch...
    ✅ All 3 checks passed
📝  Writing PR summary...
    Title: fix: add missing blank line before Deprecated comments in command.go

────────────────────────────────────────────────
PR TITLE: fix: add missing blank line before Deprecated comments in command.go
────────────────────────────────────────────────
## Summary
The SetOutput and Output methods on cobra.Command carry deprecation notices,
but the // Deprecated: paragraph was missing the required blank comment line...
```

A full run produces 8 output files in ~25 seconds. See [`sample_outputs/cobra_2172/`](sample_outputs/cobra_2172/) for a complete annotated example based on [the real merged PR #2172](https://github.com/spf13/cobra/pull/2172).

---

## Architecture

```
main.py  (CLI)
  └── agent/orchestrator.py          ← drives the 6-step loop
        │
        ├── tools/github_tools.py    ← GitHub REST API (issue, tree, file content)
        ├── tools/repo_map.py        ← builds structured catalogue of all Go files
        │
        ├── agent/planner.py         ← LLM call #1: identify files + describe fix
        │     └── tools/llm.py
        │
        ├── agent/coder.py           ← LLM call per file: produce patched content
        │     ├── tools/llm.py
        │     └── tools/diff_utils.py
        │
        ├── tools/validator.py       ← syntax / conventions / go vet checks
        │
        └── agent/pr_writer.py       ← LLM call: write PR title + body
              └── tools/llm.py
```

### Why this structure?

| Decision | Rationale |
|---|---|
| **Planner → Coder split** | The Planner reasons about *what* to change (no code). The Coder produces *how* (code only). Keeping them separate avoids the common failure mode of the model reasoning and coding in the same pass and losing track of constraints. |
| **One LLM call per file** | Each file gets its own focused prompt with the full original content. This avoids cross-file context contamination and keeps token usage proportional to actual complexity. |
| **Intermediate outputs to disk** | Every step (issue, repo map, plan, diff, validation) is written as JSON/text. This makes runs inspectable, partially re-runnable, and easy to debug — critical for an agentic system. |
| **Validator before PR writer** | Validation results are fed into the PR body so the summary is honest about what was checked. A PR that says "all tests pass" when tests weren't run is worse than silence. |
| **Graceful degradation** | If Go isn't installed, the validator falls back to heuristic syntax checks. If the LLM returns malformed JSON, a safe fallback is used. The agent never crashes silently. |

---

## Setup

### Prerequisites

- Python 3.10+
- An [Anthropic API key](https://console.anthropic.com/)
- A [GitHub token](https://github.com/settings/tokens) (no scopes needed for public repos — but avoids rate limits)

### Install

```bash
git clone https://github.com/<your-username>/go-issue-agent
cd go-issue-agent
pip install -r requirements.txt
```

### Configure

```bash
cp .env.example .env
# Edit .env and fill in your keys, then:
export ANTHROPIC_API_KEY=sk-ant-...
export GITHUB_TOKEN=ghp_...
```

---

## Usage

```bash
python main.py --repo <owner/repo> --issue <number> [--output <dir>] [--quiet]
```

### Arguments

| Flag | Required | Description |
|---|---|---|
| `--repo` | ✅ | Repository in `owner/name` format |
| `--issue` | ✅ | GitHub issue number |
| `--output` | — | Output directory (default: `./output`) |
| `--github-token` | — | GitHub PAT (or set `GITHUB_TOKEN`) |
| `--quiet` | — | Suppress progress output |

### Examples

```bash
# spf13/cobra
python main.py --repo spf13/cobra --issue 2171

# gin-gonic/gin, custom output directory
python main.py --repo gin-gonic/gin --issue 3957 --output results/gin_3957

# go-playground/validator, quiet mode
python main.py --repo go-playground/validator --issue 1100 --quiet
```

### Approved repositories

| Repository | URL |
|---|---|
| `gin-gonic/gin` | https://github.com/gin-gonic/gin |
| `spf13/cobra` | https://github.com/spf13/cobra |
| `go-playground/validator` | https://github.com/go-playground/validator |
| `golangci/golangci-lint` | https://github.com/golangci/golangci-lint |

---

## Output files

Every run writes these files to `--output/`:

| File | Contents |
|---|---|
| `issue.json` | Issue title, body, labels, comments |
| `repo_map.json` | Catalogue of all Go files with package and description |
| `plan.json` | Planner output: relevant files, fix approach, acceptance criteria |
| `changes.diff` | Unified diff — apply with `git apply changes.diff` |
| `changed_files.json` | Map of `path → complete new file content` |
| `validation.json` | Per-check results (syntax, conventions, go vet) |
| `pr_title.txt` | One-line PR title |
| `pr_body.md` | Full PR body in Markdown |
| `result.json` | Consolidated summary of all the above |

### Applying the patch

```bash
cd /path/to/local/clone
git apply /path/to/output/changes.diff
go test ./...
```

---

## How each agent works

### Planner (`agent/planner.py`)

Receives the issue text and a compact repo map. Asks Claude to return a JSON plan with:

- `problem_summary` — root cause in 1–3 sentences
- `relevant_files` — list of file paths to modify
- `fix_approach` — numbered steps (no code)
- `acceptance_criteria` — testable "done" conditions
- `risk_notes` — anything the implementer should watch for

After planning, it fetches the first 150 lines of each relevant file from GitHub so the Coder has real context.

### Coder (`agent/coder.py`)

For each relevant file, makes **one focused LLM call** with:
- The complete original file content
- The plan's fix approach and acceptance criteria
- Explicit instructions to return the **full patched file** (not snippets)

Compares the patched result against the original and generates a unified diff only where content actually changed.

### Validator (`tools/validator.py`)

Runs checks in order:

1. **Diff sanity** — non-empty, contains `@@` hunks
2. **Syntax** — `gofmt -e` if Go is available; balanced-brace heuristic otherwise
3. **Conventions** — scans for `fmt.Print` without format verb, bare `panic()`, etc.
4. **`go vet`** — if `go` is on `$PATH`, runs vet on the patched files in a temp directory

### PR Writer (`agent/pr_writer.py`)

Given the issue, plan, diff explanation, and validation results, writes a PR title and a Markdown body with Summary, Related Issue, Changes, Testing, and Notes sections.

---

## Sample output

[`sample_outputs/cobra_2172/`](sample_outputs/cobra_2172/) contains a complete, real run against `spf13/cobra` fixing the `Command.SetOutput` deprecation comment issue. This corresponds to [PR #2172](https://github.com/spf13/cobra/pull/2172), which was merged into cobra's main branch.

The agent's generated diff matches the actual merged fix exactly.

---

## Extending the system

- **Add embedding search** — replace `build_repo_map` with a vector index over file content for more precise file identification on complex issues.
- **Add `git clone` support** — swap `fetch_file_content` for local filesystem reads; faster and works offline.
- **Support actual PR creation** — add a `tools/github_pr.py` that calls the GitHub `POST /repos/{owner}/{repo}/pulls` endpoint using the diff output.
- **Add a retry/reflection loop** — feed validation failures back to the Coder for a second pass before giving up.
- **Swap the LLM** — edit the single `_MODEL` constant in `tools/llm.py`.

---

## Limitations

- Does not open a real GitHub PR (outputs a local diff + PR text)
- Files larger than ~6 000 lines may be truncated when passed to the Coder
- Issues requiring coordinated changes across 10+ files may need multiple runs
- Without `go` on `$PATH`, build validation is heuristic only

---

## License

MIT
