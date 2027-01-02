# Codex validation

Version 0.4.0 uses the existing Agent Plugins 1.0 package and ten shared skills,
not a separate Codex implementation. The Codex-specific marketplace catalog
points to the same checked-in `plugin/` directory.

## Native package smoke test (Windows)

Validated with Codex CLI 0.180.0-alpha.5.1 on January 1, 2027.

- Registered the local repository marketplace in an isolated Codex home.
- Installed version 0.4.0 using `codex plugin add`.
- Confirmed the plugin was enabled and the app-server `skills/list` response
  contained all ten enabled, namespaced skills.
- Confirmed the code-smell checklist was bundled under the refactor skill.
- No actual user plugin settings were changed.

## Authenticated workflow smoke test

Ran one controlled TDD cycle in a disposable Node.js repository using the
validated installed skill copies as project-local skills. The test used an
authenticated Codex session, with workspace-scoped automated approvals and
the project-specific patterns already configured. The first attempt was
blocked before RED by the shell approval flow; the retry completed.

- Baseline: four passing tests.
- RED: added exactly one test for the economy shipping rate at weight 3;
  four passed and one failed with the expected unknown-service error.
- GREEN: minimal conditional for that behavior; all five tests passed.
- COMMIT: the agent immediately committed the test and implementation.
- REFACTOR: the agent read the code-smell checklist, reviewed the committed
  diff, and decided not to refactor. Generalizing the constant would introduce
  untested behavior, so it correctly made no second commit.
- Final independent test run: five passed, clean working tree.

This demonstrates installation, skill discovery, and one real cycle, not a
model benchmark or proof that the code-smell guidance improves refactoring
quality. The live run used project-local copies to avoid installing in the
authenticated user's global plugin profile. A native-installed end-to-end
model trial and paired refactor evaluations remain future validation.
