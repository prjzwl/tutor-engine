# .agents/ — Agent continuity directory

Any coding agent (or model) continuing this project MUST, before changing anything:

1. Read every file here: `PROJECT_CONTEXT.md`, `ARCHITECTURE.md`, `TASKS.md`, `PROGRESS.md`, `DECISIONS.md`, `CHANGELOG.md`.
2. Read `MASTERPROMPT.md` (the specification) and inspect the current source code and `git status` / `git log`.
3. Identify completed and incomplete tasks. Do not assume a task is done just because files exist; the source code is the implementation record, these files are the continuity record.

While working: update `TASKS.md` and `PROGRESS.md` after each phase, record architectural choices in `DECISIONS.md` (never silently reverse earlier decisions), and log significant changes in `CHANGELOG.md`. Never delete these files or overwrite useful history.
