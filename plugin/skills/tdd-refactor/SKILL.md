---
name: tdd-refactor
description: |
  Guides improvement of code and tests only during the TDD refactor phase after green and commit. Enforces behavior preservation and readability. For standalone smell review use code-smell-review.
metadata:
  title: "TDD Refactor Phase Skill"
  role: "phase-skill"
  user-invocable: "false"
  contracts: "- refactor_request\n  - cycle_result"
---

# TDD Refactor Phase Skill

## Purpose
- Improve code and test design after green
- Preserve all existing behavior
- Prioritize readability over forced deduplication
- Introduce helpers/builders when they improve future test authoring

## Inputs
- Commit details from commit stage (sha/message)
- Committed baseline
- Readability goals
- Project refactor patterns from `.github/instructions/tdd-patterns.instructions.md`
- Project REFACTOR style guide at `.github/tdd-harness/project-refactor-patterns.md`
- Smell checklist at `./assets/code-smell-checklist.md`

Resolve bundled paths relative to this SKILL.md, not the working directory.
Read the project style guide first. For manual-install compatibility, fall back
to the working project's `.github/skills/tdd-refactor/assets/project-refactor-patterns.md`
if present, then to the bundled `./assets/project-refactor-patterns.md`.
Never write to the bundled fallback.

## Outputs
- Refactor diff
- Test pass evidence
- Brief decision in `cycle_result.notes` naming the smell, evidence and chosen
  refactoring, or explaining why no change would help

## Steps
1. Load the project refactor style guide using the precedence above, the bundled
   `./assets/code-smell-checklist.md`, and `./assets/surrounding-code-review.md`.
2. Inspect the GREEN commit's changes to production code and tests in
   `files_in_scope`. Read adjacent code for context. Follow project conventions.
3. For each candidate, identify what makes the code harder to read or change.
   If none warrants an edit, return `cycle_result` with `files_changed: []`
   and a short reason in `notes`. Leave `tests_pass_output` empty if no tests
   ran in this phase. Make no extra commit.
4. Apply the smallest matching refactoring. After each edit, use `tdd-test-run`
   with a `test_run_request` expecting the affected tests to pass. Verify the
   broader suite required by project policy before committing.
5. On a mismatch, stop and follow `tdd-test-run` to revert only the scoped
   refactor changes. Escalate the failure without committing.
6. Commit verified refactoring changes separately and return `cycle_result`
   with the changed files, test output and decision.

## Completion Checks
- All behavior preserved
- Any edits make the protected behavior easier to read or maintain
- Helpers/builders introduced only when justified
