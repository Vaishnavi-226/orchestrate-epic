---
name: duplicate-checks
description: Check new code on a branch for likely Sonar duplication BEFORE opening a PR, using a local token-window approximation. Reports duplicated blocks (files, line ranges, which other files they duplicate) and proposes a fix plan, but never changes code without the user's answer. Use before a PR, after assembling several work items (for example at the end of orchestrate_epic), or when a PR was flagged for duplication.
argument-hint: <ref> [base-ref] [min_tokens min_lines]
---

Run a local, read-only duplication pre-check on the new code of a branch, then report and propose a plan. This is an **approximation of Sonar, not its verdict**. Say "likely to be flagged", never claim a Sonar percentage.

## Inputs
- `<ref>`: the branch or commit to check (default: the current branch).
- `<base-ref>`: what "new code" is measured against (default: the merge base with the repo's main branch).
- Optional window: `min_tokens min_lines` (default `100` and `10`).

## How to run
```bash
python3 -I ~/.claude/skills/duplicate-checks/dupcheck.py <repo> <ref> <base> [min_tokens] [min_lines]
```
- Run it from outside the repo's working tree if possible; it uses `git archive` and `git diff` by ref, so it does not need a checkout and does not change branches, files or the index. Do not install anything.
- It reads `sonar-project.properties` (`sonar.exclusions` and `sonar.cpd.exclusions`) when present, scans only `Sources/**/*.swift`, and does NOT count tests. **It supports Swift only for now.** On a project with no Swift files under `Sources/` it prints that the check does not apply and exits. Never report that as a clean result: say that the check does not support the project's language.
- It needs `git` and `python3` only. No build, no test run, no network, nothing is sent to a Sonar server.

## What it reports
Per file: how many new lines are duplicated, their line ranges, and which other files they duplicate. The total is the share of new lines that sit in a duplicated block.

## What to do with the result
1. **Report it plainly.** List the duplicated blocks (file and line ranges, and the other files involved). Say how it differs from Sonar: window and thresholds are assumed, the new-code definition and server settings may differ, and tests are excluded. Note the calibration point below.
2. **If nothing is flagged,** say so and stop.
3. **If blocks are flagged, write a short fix plan:** what is repeated, the proposed shared helper (name, where it lives, which files switch to it), and which work items the change touches. Prefer one shared helper over many small edits.
4. **Ask the user ONCE** whether to apply the plan or leave the code as is. **Never change code before the answer.** Applying means: edit the files and make **one separate commit** for the whole dedup change (see below). Verify it with the project's build and tests for the touched code, **unless the calling flow runs the full test suite right after** (for example `orchestrate_epic`); in that case do not build or test separately, and let that single suite run be the verification, so no extra run is added.
5. If the user declines, do not repeat the question; keep the report for the PR description.

## The single dedup commit
When the user approves, put ALL dedup changes into ONE new commit, separate from any per-work-item commits and after them, with the subject `AB#<parent-id> - Shared helper: <what was extracted>` (or the repo's own convention) and a short body. Do not amend the work-item commits for this. In a PR description, list this commit in its own section.

## Calibration (update when more data is available)
- One data point so far (one iOS project): code before a refactor that moved shared wait-and-cancel code into one helper scored 12.9% (100 tokens / 10 lines) against a Sonar report of about 5% on the PR; after the refactor it scored 0.0%. The check found the right files but does not reproduce Sonar's percentage.
- The result is sensitive to the window: the same code scored 12.9%, 9.7% and 0.0% at 100/10, 150/12 and 300/20. Use the default window, and treat results as a ranking and a file list, not a measurement.
- If the user gives a Sonar report pinned to a commit, run the check on that commit and note how the numbers compare here.

## Guardrails
- Read-only until the user approves a fix. Never push, never change a branch, never touch work item state.
- Never run or call a real Sonar scan from this skill; that publishes an analysis to a server and needs the user's say-so.
- Do not report a number as accurate; report it as approximate.
