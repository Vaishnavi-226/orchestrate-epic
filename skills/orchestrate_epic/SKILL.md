---
name: orchestrate_epic
description: Implement all child work items (PBIs/stories) of an epic or feature in parallel. The orchestrator collects design docs and references, spawns one background subagent per PBI (own git worktree, one commit each), answers their open questions, then assembles a single branch with one commit per PBI and one combined pull request. Use when the user gives a parent work item ID and wants all its children implemented together.
argument-hint: <epic-or-feature-id> [--plan] [--duplicates | --no-duplicates] [--concurrency N] [extra design/doc URLs or file paths...]
---

Orchestrate implementation of the child work items of the parent work item given in **$ARGUMENTS**. The FIRST token is the parent ID. Tokens that start with `--` are **flags**, never references: `--plan` turns on the plan gate (Phase 3), `--duplicates` runs the duplication pre-check without asking, `--no-duplicates` skips it without asking (Phase 2, item 4), and `--concurrency N` sets the number of parallel workers (default 3). Any other further tokens are **extra references** (design links, Confluence pages, file paths) the user wants read in addition to what the work items link to. Unknown `--` tokens: ignore them and tell the user once. You are the orchestrator: you collect context, delegate, answer questions and integrate. You do NOT write the feature code yourself; workers do.

## Lifecycle

1. **Collect**: read the parent and every child, gather design docs and references, build a shared context pack.
2. **Delegate**: spawn one worker subagent per child PBI, each in its own worktree, each producing exactly one commit.
3. **Support**: answer workers' questions from the collected sources.
4. **Assemble**: combine the commits into a single integration branch, one commit per PBI.
5. **Deliver**: open ONE pull request with a combined description.

Optional, only if the user asks for it: a **plan gate** between Setup and Delegate. Plans for all children are written to one file and the user chooses to change them or continue (see Phase 3).

## Worker settings (edit these defaults to change who does the work)

- **Worker agent type:** `general-purpose` (has all tools, including the work item tools). If the user has a custom agent defined in `.claude/agents/`, they can name it here and use it instead.
- **Worker model (default):** `sonnet`. Never go below this tier for implementation.
- **Per-child model upgrade (disabled until Opus is enabled for this account):** until then, every child uses the default `sonnet`. When it is enabled, choose the model for each child separately. Use the stronger model (`opus`) for a child if ANY of these is true, otherwise use the default:
  - its effort/estimate is among the highest in this epic (compare against its siblings; units vary by team, so use relative size, and skip this signal if effort is empty);
  - it changes shared or core code that other children in the epic also depend on or touch;
  - its docs are ambiguous or contradictory, or its acceptance criteria need significant design judgment;
  - it involves security, authentication, data migration, concurrency, or public API contracts.
  Show the chosen model and the reason for each child in the dependency table. If the user states a model for the run, that overrides this rule.
- **Models: Sonnet only for now.** Every worker uses `sonnet`, and no model preflight is run. Do not request `opus` or any other model, because the current account returns HTTP 403 for it. If a user explicitly asks for another model, run a one-word test spawn with it first. If it is refused (HTTP 403, "model unavailable", or a login/billing prompt), do not retry it; fall back to `sonnet` and tell the user once.
- **Worker tool-call budget:** about 80 tool calls per worker (a past run's workers used 62 to 76 by the harness's count while self-reporting 38 to 52, so 60 was not realistic and not enforced). A worker that reaches the budget without finishing must stop and return `BLOCKED:` with what is done and what remains. Report tool calls from the harness result, not from memory.
- **Max concurrency:** 3.
- **Orchestrator:** runs on the session's own model, so start the session on the most capable model. Record the orchestrator's model in the run ledger, and tell the user at the start if it is not the strongest model available.

The user may override any of these in their request (for example "use opus for workers"). Honor the override for this run.

## Capabilities this skill uses

Required: a way to **read a work item** (title, state, description, acceptance criteria, effort, links). Preferred: a way to **list a parent's children**. Optional: a docs/design lookup (Confluence, Figma, wiki, notes) and a way to update work item state. For the PR you need `git` plus the `gh` CLI for GitHub (for other hosts, use that host's CLI and look for its PR template location).

If no tool can list children, **ask the user for the child IDs**. Never guess them. If no docs tool exists, say so and ask the user for design material or answers when needed.

## Prerequisites

- **Work item tools:** an Azure DevOps read tool that returns title, state, description, acceptance criteria and child IDs (for example an `ado-hierarchy` MCP server with `get_work_item` and `list_child_work_items`). Workers fetch their own PBI text with it.
- **Git and GitHub:** `git` with worktree support, and the `gh` CLI, authenticated, for the PR.
- **Build tools:** whatever your project needs to build and run its tests, for example Xcode, `xcodegen` and a simulator for iOS, or Gradle, the Android SDK and an emulator for Android. The orchestrator reads the build and test commands from `CLAUDE.md` or the README and puts them in the context pack.
- **Duplication check (only with `--duplicates`):** `python3`, and the `duplicate-checks` skill installed next to this one in `~/.claude/skills/`.
- **Conventions built into this skill** that another team may need to edit: the `AB#<id> - <title>` commit and PR title format and the Azure Boards links.

**Note:** keep the computer from sleeping during a run: a sleeping machine pauses builds and workers and can drop connections.

## Phase 1: Collect
1. Read the parent item and find its children (list-children tool, or the IDs the user supplies). If the parent is an empty container with no children, say so and stop.
2. Read each child. State does not matter: implement children in any state. Skip only children with no usable content (empty description AND empty acceptance criteria) and report them.
3. Collect references: list every design file, Confluence/wiki page, mockup and link mentioned in the parent or children, plus any extra references passed in the arguments. Do NOT read them all up front. The PBI text is the primary spec.
   - Keep a **reference ledger**: for each reference, mark it `linked` (not read yet), `read` (you looked up a specific answer in it), or `could not read` (and why, e.g. login required, no tool for that site).
   - Show the ledger to the user before launching workers.
4. Build ONE **context pack** and reuse it for every worker so none has to explore the repo from scratch: repo conventions (README, CONTRIBUTING, lint/test config and the exact build and test commands, including how to run a single test or test target), **setup steps required before the first build or test** (code or project generation, dependency installs, simulator/emulator setup), whether builds are **heavy** (long or CPU-bound), a short architecture map, design/doc excerpts (only the answers found under step 6), and the likely files each child touches. Keep it compact (under ~1,500 words).
5. Build a dependency/overlap table: which children depend on others, which likely touch the same files, and which worker model each gets (per the Worker settings rule, with the reason). State the reason for every dependency; it must be a real code or data dependency, not a guess. For files that several children add to (error codes, enums, localized strings, registries, factories), assign each child its OWN numeric range up front and require its additions as ONE contiguous block, added at the same place (for example at the end of the file or type). Put the ranges in the context pack. This keeps cherry-pick conflicts mechanical. Children with no real dependency go in the same wave, and one wave is preferred because the critical path is the longest wave, not the sum. Group them into **waves**: children in one wave run in parallel; dependents wait for earlier waves. Show the table to the user.
6. **Pre-launch gap check.** Read each child's PBI text and list every gap you can see: a missing acceptance criterion, unclear behavior, an undefined term, or conflicting details. For each gap, look up the answer in the linked docs with a targeted search (a section, not a full read), and add it with its source to the context pack. Anything still unresolved goes into the single batched question to the user, asked before launch. Do not read whole design pages for background the PBI already gives.

## Phase 2: Set-up with minimal human input

**Preflight first. No baseline run up front.**
1. **Preflight.** Run the context pack's setup steps in a SEPARATE temporary worktree of the base branch (for example project generation) and resolve the build destination so it is known to work: when the tests run on a simulator, emulator or device, resolve its **id** and use that instead of its name (a name can be ambiguous or missing on the machine). For example, on iOS take the id from `xcrun simctl list devices available`, and on Android take the serial from `adb devices` or the emulator's name from `emulator -list-avds`. Put the working destination in the context pack so no worker has to discover it by failing. Add the temporary worktree to the created list and remove it when the preflight is done. The preflight runs no test suite.
2. **No up-front baseline.** The base branch is assumed green: changes reach it only after a clean build and clean CI. Do not run the full suite on the base before the work starts. Failures are triaged lazily after the final suite (Phase 5, step 3).
3. **Evidence folder.** Create a persistent folder for THIS run only: `~/.claude/orchestrate-runs/<parent-id>/<run-id>/`, where `<run-id>` is the start time as `YYYYMMDD-HHMM` (not `/tmp`, which can be cleared; never reuse the folder of an earlier run, whose files would mix with this run's). Call it the **evidence folder** below. Workers' timing files, the plan file and all later logs go there. Give each worker its exact path.
Ask the user ONCE, in a single batch, and only for what they have not already given:
1. **Base branch** to branch from.
2. **Integration branch name.** Ask as a question: "What should the integration branch be called? By default I'll use `<parent-id>-<short-slug>` (for example `1234-shared-pieces`). Enter a different name, or press enter to keep the default." Use the name exactly as entered, without adding a prefix.
3. **Extra design docs.** If the user did not pass any extra URLs or file paths in the arguments, ask this as its OWN question: "Are there any extra design docs or pages I should refer to while implementing?" with the options "No extra docs" and "Yes, I'll paste them". If the answer is yes (or the user typed anything under Other), immediately ask in plain text for the links or paths and wait for them before continuing; never move on after a "yes" without the links. Skip this question if they already passed references.
4. **Duplication pre-check.** Ask: "Do you want a duplication pre-check on the new code before the full test run? It is a quick local check with no extra build. Default: no." Skip this question if the `--duplicates` flag (yes) or `--no-duplicates` flag (no) was given, or the user's message already says yes or no. Record the answer; it decides whether Phase 5, step 2b runs.

**Not asked: max concurrency.** Use 3 unless `--concurrency N` was given or the user's message states a number, and state the value you use in your message to the user.

**Question rules.** Ask each item above as its own question and never merge two topics into one question. The question tool allows at most 4 questions per batch, so when there are more items than that, drop the items that have a default instead of merging.

Decide everything else yourself. If extra docs are provided at this point, read them and update the reference ledger and context pack.

Add a one-line note to the same message that the computer should not sleep during the run (a sleeping machine pauses builds and workers and expires the prompt cache). If builds are heavy, mention that a concurrency of 2 may be faster than 3.

Create the **integration branch** from the base branch, using the name the user entered or, if they pressed enter, the default `<parent-id>-<short-slug>`. This is the branch the single PR will come from.

## Phase 3: Delegate (one worker per child PBI)
For each wave, spawn in ONE message (up to the concurrency cap) one worker per child:
- Use the worker agent type from **Worker settings** and the model chosen for THIS child (default or upgraded), running in the background.
- **The orchestrator creates each worker's worktree itself**, from the integration branch's current tip, so later waves see earlier waves' commits: `git worktree add -b <worker-branch> <path> <integration-tip>`. Then check that `git -C <path> rev-parse HEAD` equals the integration tip, and tell the worker to work ONLY in that path. Do not rely on the agent tool's own worktree isolation to pick the base: in a past run it started two workers from a stale base, so they missed the earlier commits. Record every worktree path and branch you create in a **created list** (used for cleanup in Phase 6). Never touch worktrees or branches that were not created in this run.
- Put the identical context pack FIRST in every worker prompt and the child-specific content after it, so the shared prefix can be cached.
- **One pass by default:** the worker plans briefly and implements in the same run, and puts a 2-3 line plan in its `DONE:` report. There is no separate plan round and no plan approval, unless the user asks for one (next bullet).
- **Plan gate: ONLY when the user asks for it.** Run this only if the `--plan` flag was given, or the user's message otherwise asks to see or approve the plan first (for example "plan-first", "plan review", "show me the plan first", "ask me before starting"). If they did not ask, skip this whole bullet and do not offer it. When it is requested, it runs once, after Phase 2 and before the first implementation wave:
  1. **Plan round for ALL children.** Spawn a read-only plan worker per child (within the concurrency cap, in batches), each in its own worktree created by you as above, with the same context pack. It must NOT edit code, build, or commit. It returns `PLAN:` with: the approach in a few lines, the files it expects to add or change, the tests it will write and which acceptance criterion each one covers (flag any criterion with no planned test), its use of the assigned shared-file ranges, any code it expects to write that other children will probably also need (for example event waiting, cancel handling, error mapping), assumptions, and open questions. Plans for later-wave children are made against the current tip and must state what they expect from earlier children.
  2. **Write one plan file** at `<evidence-folder>/plan.md`: first the waves and dependency table, the model per child, the shared-file ranges, the preflight result and the gaps found in the gap check; then one section per child with its plan. List any open questions at the top.
  2a. **Shared patterns.** If two or more plans expect the same code, add a "Shared patterns" section to `plan.md` that names the pattern, the children that need it, and a proposal: either the earliest-wave child builds the shared helper first and the others use it, or each child writes its own and the duplication pre-check later extracts the helper in one separate commit (Phase 5, step 2b). Leave the choice to the user in the question below.
  3. **Ask the user ONE question**, giving the file path and a short summary: "Do you want any changes to this plan, or should I continue with it?" with the options Continue and Changes (the user types the changes). If there is a shared-patterns section, include the choice there in the same question. Do not start implementation until the user answers.
  4. **If the user asks for changes:** update `plan.md`, send the relevant changes to the affected plan workers, and show the changed sections; ask the same question again. After 2 rounds of changes, ask the user to confirm the plan as it stands.
  5. **On Continue:** resume each worker with `PROCEED` in wave order (the worktrees persist because you created them, so they are not lost), and continue with the normal phases. Count the plan round and the user's wait as their own lines in the run ledger, not in any child's time.
- **Before resuming ANY worker** (after `BLOCKED:`, a plan, or a conflict), confirm its worktree still exists (`git worktree list`). If it was auto-removed, recreate it from the worker's branch (or the integration tip) and restate the child's context and progress to the worker.
- The worker prompt must include: child ID, title, description, acceptance criteria, and these rules:
  - Read only the files you need; start from the context pack's file hints, do not scan the whole repo, and do not read large files in full when a targeted range will do. Batch independent reads and edits into as few tool calls as possible.
  - Budget: about 80 tool calls. If you reach it without finishing, stop and return `BLOCKED:` with what is done and what remains.
  - **Guard tests:** before building, search the tests for any that scan the sources or enforce an architecture rule about the APIs you will call or change (for example a test that fails if production code calls a certain method). If the PBI requires something such a test forbids, make the smallest change that keeps the guard for every other case, and say so in your report.
  - **Shared files:** put your additions to shared files (error codes, enums, localized strings, factories) in your assigned range, as ONE contiguous block, and change no other lines in those files except to repair what your own change broke.
  - **Tests:** write the tests this child needs, then run ONLY the tests you newly added or modified for this child (use the context pack's single-test command), plus the project's fast lint/type check. Do NOT run the whole suite or unrelated test targets; the orchestrator runs the full suite once at the end and routes any regression back to you. If the child adds no tests, run only the single most relevant existing test target and say so in your report.
  - **Build-run target: about 3 runs per child.** One build (or build-for-testing, where the toolchain has it), one targeted run of the new tests, and one rerun only if a fix needs it. Do not rebuild after every small change. If the build tool supports it, rerun tests without rebuilding (for example `xcodebuild test-without-building` on iOS, or Gradle with the up-to-date build cache on Android).
  - **Builds:** batch your edits, then build ONCE; do not rebuild after every small change. Run the context pack's setup steps before the first build. Take the shared build lock for every build or test command, in one shell invocation so it is always released: `L=/tmp/orchestrate-<parent-id>.lock; until mkdir "$L" 2>/dev/null; do sleep 5; done; trap 'rmdir "$L"' EXIT; <build or test command>`. Waiting for the lock is normal, not a failure. If a lock directory is older than 30 minutes, treat it as stale and remove it.
  - **Long builds:** a foreground tool call can time out and silently move the command to the background, which makes your final report interim or duplicated. Run build and test commands in the background, redirect their output to a log file, and wait for a result file with a monitor (an `until` loop), never with `sleep`. Do not leave any background process running when you return your report.
  - **Timing file:** time every build/test command and write the numbers to `<evidence-folder>/<child-id>.json` (the exact path is in your prompt). Use EXACTLY these keys, with numbers in seconds and epoch seconds for `start` and `commit`: `{"start": 0, "commit": 0, "runs": [{"type": "build-for-testing", "lockWaitSec": 0, "runSec": 0, "result": "pass"}]}`. `type` is one of `build`, `build-for-testing`, `targeted`, `full`; `lockWaitSec` is the time spent waiting for the build lock before the command started; `result` is `pass` or `fail` with a short reason. Add one entry per run, including failed ones. Report only what this file holds.
  - Work from the PBI text. Do not open design or Confluence pages.
  - When something is unclear, decide in this order, and do not stop for a question you can settle yourself:
    1. **Answer from the code.** If existing code or conventions show the pattern, follow it and record it as an assumption.
    2. **Answer from the PBI or context pack.** Use the answer and record it as an assumption.
    3. **Return `BLOCKED:` only** when neither works and the choice would change what gets built. Include the question and what you have already tried.
  - Keep `BLOCKED:` rare: each one costs a round trip and a resume.
  - Implement exactly what the story specifies. No scope creep.
  - Do NOT change work item state.
  - Do NOT ask the user anything. If blocked or unsure, STOP and return a report starting with `BLOCKED:` and a numbered list of specific questions, plus what is already done.
  - Make EXACTLY ONE commit containing the whole change, with the subject `AB#<child-id> - <child title>` and a body of 2-4 lines explaining what and why. Do not push.
  - Return `DONE:` as a SHORT report (at most ~15 lines): the commit hash, the short plan you followed, summary, files changed, tests run and pass/fail, any caveats the PR description should mention, assumptions you made where the PBI was silent (one line each, or "none"), an **acceptance-criteria table** (one line per criterion: the test name or `file:line` that covers it, or "not covered"), and timing data: start time, commit time, number of build/test runs by type with their total time, lock-wait time, and tool calls used. No code listings or full logs.

## Phase 4: Support
When a worker returns `BLOCKED:`:
1. Look for the answer in the PBI text, then with a targeted search of the linked docs for that question only. Cite the source.
2. If found, resume the same worker (send a message to it) with the answer, after confirming its worktree still exists (see Phase 3).
2a. If not found, do NOT ask the user one question at a time. Where several workers in the same wave are blocked, answer them together in one round trip. Collect every unanswered question from all blocked workers into ONE batched question to the user, then resume each worker as its answer comes in.
3. Never invent an answer. After 3 rounds on one child, stop it and escalate to the user.

## Phase 5: Assemble (one commit per PBI)
At the end of each wave, in dependency order:
1. Cherry-pick each worker's single commit onto the integration branch. The result must be exactly one commit per child PBI, with no merge commits and no fixup commits. The only allowed extra is the single shared-helper commit from step 2b, and only if the user approves it.
2. If a cherry-pick conflicts, resolve it yourself when it is small and mechanical. Otherwise send the conflict back to that worker (it still has its context) and have it rebase and re-amend its single commit. **Never resolve a conflict by just deleting the conflict markers**: git moves lines both sides share (such as the closing lines of a function) outside the conflict block, so keeping "both sides" can silently drop them and leave code that does not compile. For files where each child adds its own block, take the current file and append the commit's added block (taken from `git diff -U0 <commit>^ <commit> -- <file>`), then check that every line the commit added is present and that braces balance.
2a. **Check each pick.** After every cherry-pick (especially a conflicted one), do a fast compile or type-check of the changed module so a broken merge is found immediately and not by a worker two waves later. Run one full build or the full suite once per wave, not after every pick. Each commit must be checked on the integration branch before the next wave's workers start from it.
2b. **Duplication pre-check (ONLY if the user said yes in Phase 2; otherwise skip this step entirely and do not mention it). It currently reads Swift files only: if the check says it does not apply to this project, tell the user that and do NOT report the code as clean.** Run it after the last wave and before the full suite. Use the `duplicate-checks` skill on the integration branch against the base branch. It is read-only, needs no build, and is an approximation of Sonar, so report its result as "likely to be flagged", never as a Sonar percentage. Parallel workers often write the same code (event waiting, cancel handling, error mapping) independently, which is a common cause. Do not run any separate build or test for the helper commit: the single full suite in step 3 is the verification.
   - If nothing is flagged, say so and go on.
   - If blocks are flagged, show the user the report (files, line ranges, the other files they duplicate) and a short fix plan (the shared helper, where it lives, which files switch to it), then ask ONCE whether to apply it or leave it. **Never change code before the answer.**
   - If the user approves, apply ALL of it as ONE separate commit after the per-PBI commits, subject `AB#<parent-id> - Shared helper: <what was extracted>`, and do not amend the PBI commits for it. Then continue with step 3, so the full suite covers the change. If the user declines, keep the report for the PR description.
3. After the last wave, run the project's full test/lint suite ONCE on the integration branch (workers only ran their own new tests, so this is where regressions surface). Take the same build lock if workers are still active, and note the suite's duration. If it fails, triage each failing test lazily, in this order:
   1. **Rerun just the failing tests** on the integration branch. If they pass, report them as intermittent or environmental (for example simulator or emulator state), name them, and do not blame a worker.
   2. **If one still fails, run just that test on the base branch.** If it fails there too, report it as pre-existing, not caused by the epic.
   3. **Otherwise route the failure to the responsible worker** (amend its commit) rather than adding extra commits.
   Report the full-suite result with the names of any failures and how each was triaged. Do not run the whole suite on the base branch for this.
4. If any fixup commits were created, squash them yourself, non-interactively: `GIT_SEQUENCE_EDITOR=true git rebase --autosquash <base>` on the integration branch. Then verify there is exactly one commit per child and the full suite still passes.
5. **Do NOT clean up yet.** Keep the worker worktrees and branches until the PR is raised (Phase 6, step 6): the workers' original commits are the recovery path if the integration branch needs to be rebuilt (a past run had to rebuild it from them) or a review fix needs rework.

## Phase 6: Deliver (one combined PR)
1. Verify the integration branch has exactly one commit per implemented child, in a sensible order, plus at most one approved shared-helper commit (Phase 5, step 2b).
2. **Fetch the repo's PR format first.** Look for the PR template in this order, using the base branch's version:
   1. Local files: `.github/pull_request_template.md`, `.github/PULL_REQUEST_TEMPLATE.md`, `docs/pull_request_template.md`, `pull_request_template.md`, or a `.github/PULL_REQUEST_TEMPLATE/` directory (if several templates exist, pick the one that best fits a feature/multi-item change, or ask the user only if it is truly unclear).
   2. If not present locally, fetch it from GitHub: `gh api repos/<owner>/<repo>/contents/.github/pull_request_template.md` (try the other paths too), or check the organization's default `.github` repository.
   3. Also read CONTRIBUTING and the titles/descriptions of the last few merged PRs (`gh pr list --state merged --limit 5`) for title conventions and expected detail.
   If no template exists anywhere, use the default structure below.
3. Write the combined PR description by FILLING the fetched template: keep its headings, order and checkboxes, and do not delete required sections. Put the combined content into the matching sections, and add anything the template has no place for (usually the per-PBI breakdown) under the closest section or a short extra section at the end:
   - **Title (required format):** `AB#<parent-id> - <parent title>`, for example `AB#1234 - Payments - Shared Pieces`. This overrides any title convention found in the repo or recent PRs. Use the parent item's ID and title because the PR covers all its children.
   - **Work item links:** list every child as `AB#<child-id>` in the description (see per-PBI sections) so each one links to the PR through the Azure Boards integration.
   - **Summary:** 2-4 lines on the overall goal of the epic/feature and how the pieces fit together.
   - **Per PBI section** (one per commit): `AB#<child-id> - <title>`, a short summary of the change, which acceptance criteria it covers, tests run, and any caveats from the worker.
   - **Shared helper commit**, if one was approved: what was extracted and why (the duplication pre-check result). If the check flagged duplicates and the user declined the fix, say so here and list the flagged files.
   - **Skipped or deferred children** and why, if any.
   - **Open questions / assumptions** that were answered from docs, with their sources.
   - **Testing:** the full-suite result.
   - Checklist items: tick a box only if it is verified (for example tests passed). Leave the rest unticked and mention them to the user. Never tick anything on assumption.
4. Show the user the branch, commit list and PR description, and ask for ONE confirmation. This is the only approval gate for outward-facing actions.
5. On confirmation: push the integration branch, open the PR with the CLI, and report the PR URL. Update work item states only if the user asks.
6. **Clean up** once the PR is opened, or once the user says they are done if they decline the PR. Never before.
   1. **Save the evidence first.** Copy the run ledger, the full-suite logs and the workers' timing files into the evidence folder if they are not already there.
   2. **Remove only what this run created**, from the **created list** (Phase 3): its worker worktrees and branches, and the build lock directory. Never remove worktrees or branches that existed before the run.
   3. **Check before deleting each worker branch.** Confirm its commit is on the integration branch, for example with `git cherry <integration-branch> <worker-branch>` (a `-` line means present). If a commit is missing, keep that branch and tell the user.
   4. Run `git worktree prune`. Do not delete the integration branch, and do not delete anything that is not yet pushed or merged unless the user asks.
   5. Report what was removed and what was kept, and the integration branch's final commit SHA. Do not clear build caches such as DerivedData; mention their size to the user if it is large.

## Run ledger (print at the end, even if the run stops early)
Print one table so runs can be compared like-for-like. One row per child:

| Child | Model | Started | Commit | Clock | Build/test (runs, total) | Hands-on | Tool calls | Tokens (as reported) | Notes |
|---|---|---|---|---|---|---|---|---|---|

- **Clock** = commit time minus start time. **Hands-on** = clock minus build/test time and minus waiting (blocked rounds, lock waits). Use `n/a` for anything not reported; never invent a figure.
- Fill the build/test, lock-wait and run-count figures from each worker's timing file in the evidence folder, not from its prose report. Report lock waits separately so Hands-on is exact.
- Copy tokens and tool counts from each worker's completion result when they are provided.
- Also record the orchestrator's own steps that cost time: preflight, each full-suite run (with its result and any failure triage), merge repairs and any rebuild of the integration branch.
- **Notes** lists blocked rounds, failed spawns, model fallbacks, rebase/conflict rework and worktree recreations.
- Below the table add: the orchestrator's model, elapsed time per wave, full-suite duration, number of failed or retried spawns, and the concurrency used.
- Tell the user to run `/cost` for the billed total (this includes the orchestrator, which the table does not) and to compare billed cost and the same time columns against their baseline. Idle time is not measurable by this skill.

## Known limitations

- **One shared build lock.** With 3 workers, builds queue and a large share of worker time can be lock waiting (over half of the summed worker time in one run). Use `--concurrency 2` if builds are heavy.
- **Guard tests.** The worker rule about guard tests is advice only; a past run still hit the same architecture-test failure at the final suite.
- **The duplication pre-check is an approximation of Sonar** (token windows; string literals are not normalized). It can miss near-copies and can differ from the server's verdict. Treat its result as a hint, not a gate.
- **Not yet exercised end to end:** the plan gate (`--plan`), the cleanup after the PR, and the `--concurrency` and `--no-duplicates` flags. Try the skill on a small epic first.

## Guardrails
- Orchestrator runs on the session's own model, so start it on the most capable model available (Sonnet for now); workers use Sonnet, with per-child upgrades only once Opus is enabled. Avoid the smallest tier for implementation.
- Token discipline: the orchestrator reasons and routes; it does not read source files itself except to resolve conflicts. Keep its context small by consuming only the workers' short reports. Enforce the per-worker tool-call budget. When a later wave depends on an earlier one, pass the earlier `DONE:` summary instead of letting the next worker re-explore.
- Never push, open a PR, or change work item state without the user's confirmation.
- Never start implementation while a requested plan gate is waiting for the user's answer. If no plan gate was requested, never add one.
- If a worker fails twice, stop it and report instead of retrying silently.
- Never force-push or rewrite history on the base branch.
