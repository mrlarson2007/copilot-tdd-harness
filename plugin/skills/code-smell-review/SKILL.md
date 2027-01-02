---
name: code-smell-review
description: >
  Review requested code or tests for possible code smells and candidate
  refactorings; report findings by default or apply selected refactors when
  explicitly requested. Works independently of the TDD workflow.
metadata:
  user-invocable: "true"
---

# Code Smell Review

Use this skill for a standalone review or an explicitly requested refactor.
Do not invoke `tdd-refactor` or start a TDD cycle: that skill is a phase with
its own contract.

Read `../tdd-refactor/assets/code-smell-checklist.md` as the canonical
detection and candidate-refactoring guidance, resolving the path relative to
this SKILL.md. The checklist is a starting point, not a mandate to find a smell.
Follow applicable repository instructions and project conventions, including
`.github/tdd-harness/project-refactor-patterns.md` when present. Read the
requested scope and relevant surrounding code for context.

## Review mode

Review mode is the default, including requests to find smells or suggest
refactorings. Do not edit files, commit, or push.

Report each possible smell with its exact file and line or symbol, concrete
evidence, why it matters, candidate refactoring(s), confidence and tradeoffs.
Make findings actionable for another coding agent and distinguish uncertainty
from established behavior. Do not invent smells. If no changes are warranted,
say so explicitly.

## Fix mode

Enter fix mode only when the user explicitly requests applying refactorings.
Agree on the selected candidates and approved file scope before editing; ask
when either is unclear. Preserve unrelated user changes. Inspect the working
tree and establish a baseline with relevant tests before editing when available;
stop and report a failing baseline rather than attributing it to the refactor.
If tests are unavailable, disclose that limitation before editing.

Make the smallest behavior-preserving changes within the approved scope.
Preserve public APIs, error behavior, side effects, existing tests and coverage.
After changes, independently rerun the relevant tests when available, and run
any broader checks required by project conventions. Stop and report failures,
retaining unrelated changes; do not claim success or silently discard user work.
If tests are unavailable, report the limitation and do not claim the fixes are
verified.

Do not commit or push without authorization. Report the changes, tests and
results, limitations, and any remaining tradeoffs or candidates.
