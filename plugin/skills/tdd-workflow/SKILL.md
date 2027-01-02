---
name: tdd-workflow
description: >
  Opt-in strict TDD workflow. Use when the user explicitly requests TDD
  or selects the tdd agent. Guides the RED→GREEN→COMMIT→REFACTOR
  cycle with one-test-per-cycle discipline, edge-case-first ordering, minimal
  green implementations, and explicit verification checkpoints.
metadata:
  title: "TDD Workflow Skill"
  user-invocable: "true"
---

Only activate when the user explicitly requests TDD or selects the `tdd` agent.
Installing this skill alone must not change the default coding workflow.

Load installed skills by name or resolve sibling `../<skill-name>/SKILL.md`
paths relative to this SKILL.md, not the working repository. Treat bundled
assets as read-only. Keep project-specific configuration in the working project.

This skill assumes a concrete target behavior has already been chosen by the
user or by `tdd-planning`. It governs execution discipline; it does not decide
which feature slice to implement next.

## Standalone Entry

Apply this section only when the user invokes this skill directly (for example
`$tdd-workflow` in Codex). Skip it when the `tdd` agent or `tdd-cycle-runner`
already supplies the chosen behavior.

1. Plan or clarify the request with `../tdd-planning/SKILL.md` until one
   behavior is chosen.
2. Read `.github/instructions/tdd-patterns.instructions.md` and the
   `.github/tdd-harness/` pattern files in the working project. If any are
   missing, run `../tdd-setup/SKILL.md` and get its confirmation before
   anything is written. Project-specific naming and test-runner conventions
   take precedence over the bundled defaults.
3. Act as the single agent and run `../tdd-cycle-runner/SKILL.md` for one
   cycle by default, or repeat cycles until the requested feature is complete
   when the user asks. Verify with the project's real test commands.
4. Follow the rules below: commit immediately after GREEN, then commit
   verified refactoring separately after the code-smell checklist.
5. Preserve unrelated edits, stage only files for the current behavior, and do
   not push.


## Core Rules (Distilled)

1. Never write production code before a failing test (RED first).
2. Write exactly one new test per TDD cycle (one behavior at a time).
3. Prefer edge cases first, then happy-path coverage.
4. In GREEN, write the smallest possible code to pass the failing test only.
5. Every RED, GREEN, and REFACTOR edit must be followed by an explicit VERIFY step.
6. If VERIFY disproves the expected result, revert only the in-scope changes from
  the current step and return to the preceding step.
7. Do not refactor while any test is failing.
8. Keep tests permanent; do not delete or weaken tests to force passing results.
9. **Commit immediately after GREEN** — test + production code together in one commit.
10. **Commit again after REFACTOR** — if any refactoring was done, commit the cleaned-up code before starting the next RED cycle. Never carry uncommitted refactoring into the next cycle.

## Test Naming and Discovery

Follow the project's test naming conventions and the test runner's discovery
requirements first. For example, Go test functions must begin with `Test`
and reside in a `*_test.go` file. If there is no project-specific convention
and the runner accepts it, use the fallback `WhenCondition_ShouldExpectedOutcome`.
Verify that the new test was discovered and actually ran before accepting RED;
a command returning success with zero matching tests is not verification.

Examples:
- `WhenInputIsNull_ShouldThrowValidationError`
- `WhenCartIsEmpty_ShouldReturnZeroTotal`
- `WhenTokenIsExpired_ShouldReturnUnauthorized`

## Execution Discipline

### RED
- Add one failing test for the next behavior.
- VERIFY the expected failing result through `tdd-test-run`.
- No production code edits.

### GREEN
- Make the failing test pass with minimal code.
- VERIFY the expected passing result through `tdd-test-run`.
- Avoid speculative functionality.
- Keep all existing tests green.

Minimal GREEN examples:
- Return a constant required by the test (temporarily) instead of building broader logic.
- Add the narrowest conditional branch needed for the new failing edge case.
- Create only the smallest helper needed to satisfy current assertions.

### COMMIT (after GREEN)
- Stage and commit test + production code together.
- Keep scope to one completed behavior.
- **This commit is mandatory. Do it immediately after GREEN verification succeeds.**
- Do not insert formatting, cleanup, refactoring, or next-slice planning between
  GREEN and this commit, except for removing unstaged build artifacts that should
  not be committed.
- Entering REFACTOR before this commit is a protocol error.

### REFACTOR
- Improve design/readability only with tests green throughout.
- VERIFY after refactoring through `tdd-test-run` before claiming behavior is preserved.
- No behavior changes, no new features.
- If behavior changes are needed, start a new RED cycle.
- Always review the changed production code and tests after the GREEN commit.
  Use the smell checklist at `../tdd-refactor/assets/code-smell-checklist.md`,
  relative to this SKILL.md.
- If a smell reveals a concrete local improvement, apply the smallest matching
  refactoring before the next RED. Otherwise explain briefly why the code
  should stay as written and skip the edit and extra commit.
- **If you made any changes during REFACTOR, you must commit them before starting
  the next RED cycle.** Use a commit message that describes the design improvement
  (e.g. `refactor: extract helper`, `style: rename for clarity`).
- Carrying uncommitted refactoring into the next cycle is a protocol error.

## Quick Self-Check Before Handoff

- Did I add exactly one test for exactly one behavior?
- Does the test follow the project and runner conventions (or the fallback),
  and did the intended test actually run?
- Did I cover an edge case first when applicable?
- Is GREEN implementation minimal and only for current test?
- Did I run VERIFY after the last edit and get the expected result?
- If VERIFY failed, did I revert only the current step's in-scope changes?
- Are all tests passing before refactor/commit transitions?
- **Did I commit immediately after GREEN? (mandatory — not optional)**
- **After the GREEN commit, did I check the changed code and tests for smells
  and explain the refactoring or the decision to leave the code alone?**
- **If I refactored, did I commit the refactoring before starting the next RED?**

## Required Handoff Context

Before using this skill, make sure you can state:

- the single behavior being implemented now
- the failing test or the exact test you are about to add
- why this is the next smallest slice

If you cannot state those without guessing, go back to `tdd-planning` before
starting RED.
