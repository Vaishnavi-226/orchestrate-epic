# How a run works

## The steps

1. **Collect.** Reads the parent and every child, lists the design docs they link to, and builds one shared context pack and a dependency table (waves). Gaps in the PBI text are looked up in the docs or put into one question to you.
2. **Set up.** A short preflight (project generation, a working simulator or emulator id) and a few questions: base branch, integration branch name, extra design docs, and whether to run the duplication check. There is no baseline test run on the base branch: it is assumed green.
3. **Plan gate (only with `--plan`).** Every PBI is planned first by a read-only worker. The plans go into one `plan.md`, and you choose to change them or continue before any code is written. If several PBIs need the same code, the file proposes a shared helper and lets you choose.
4. **Delegate.** The orchestrator creates one worktree per PBI from the integration tip and starts up to 3 workers in the background. Each makes exactly one commit and returns a short report with a table mapping each acceptance criterion to a test.
5. **Support.** Workers that are stuck return `BLOCKED:`. The orchestrator answers from the PBI text or the docs, or asks you once for all of them.
6. **Assemble.** Cherry-picks each commit onto the integration branch, checks every pick, optionally runs the duplication check, then runs the full test suite once. Failing tests are triaged lazily (rerun, then run on the base) before anything is blamed on a worker.
7. **Deliver.** Fills the repo's PR template, shows you the branch and description, and asks for ONE confirmation before pushing.
8. **Clean up.** After the PR is opened, it saves its evidence and removes only the worktrees and branches it created.

At the end it prints a **run ledger**: per PBI, the start and commit times, build/test time, lock waits, hands-on time, tokens and notes.

## What to expect

- **Time:** in one test on a six-PBI epic, the run took about 2.5 hours to the PR confirmation. All six commits landed in about 1.5 hours.
- **Build contention:** workers share one build lock, so builds queue. In that test, more than half of the summed worker time was spent waiting for the lock. `--concurrency 2` may be about as fast.
- **Cost:** compare billed cost with `/cost`. Cache writes are expensive, so idle gaps and sleep raise the cost.
- **Dependencies limit the speedup:** chained PBIs run in later waves.
- **Duplication:** workers cannot see each other's code, so each may write its own copy of common code (waiting for events, cancelling operations). The plan gate lets you choose a shared helper up front, and `--duplicates` checks for it afterwards.

## Known limitations

- The duplication check supports Swift only for now. On other projects it says it does not apply, which is not a clean result. It is also an approximation of Sonar (token windows, string literals not normalized), can miss near-copies, and can differ from your server. Treat it as a hint, not a gate.
- The test runs were on iOS only. Android should work in principle, because the build and test commands come from your repo's `CLAUDE.md` or README, but it has not been tried.
- The guard-test advice to workers does not always prevent an architecture-test failure at the final suite.
- Not yet exercised end to end: the cleanup after the PR, and the `--concurrency` and `--no-duplicates` flags.
