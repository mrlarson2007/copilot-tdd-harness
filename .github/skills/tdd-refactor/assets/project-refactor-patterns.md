# Refactoring after GREEN

Check the current change against these common smells. Choose a refactoring
only when the evidence fits and the result makes the protected behavior clearer.

| Smell | Evidence in the changed code | Candidate refactoring |
| --- | --- | --- |
| Mysterious Name | A reader must inspect the implementation to learn what a name means. | Rename Variable or Rename Function using the domain term. |
| Duplicated Code | The same rule must change in several places. | Extract Function for the shared rule. Leave coincidentally similar code separate. |
| Long Function (Long Method) | A distinct subtask obscures the main sequence. | Extract Function named for the subtask. |
| Nested Conditionals | Exceptional cases bury the normal path. | Replace Nested Conditional with Guard Clauses, preserving evaluation order and side effects. |
| Long Parameter List | Several arguments repeatedly travel together as one concept. | Preserve Whole Object if one exists, or Introduce Parameter Object within the current scope. |
| Speculative Generality | A wrapper or extension point adds indirection with no current purpose. | Inline Function or Collapse Hierarchy where the extra layer is unnecessary. |
| Duplicate Test Code | Cases repeat the same behavior and differ only in data. | Parameterize Test with named cases, a theory or a table. Preserve every case and assertion. |
| Brittle Test Setup | Irrelevant setup hides the inputs that determine the outcome. | Extract Function for shared setup. Keep decisive inputs and expected values visible in the test. |

Check temporary GREEN fakes too. Simplify repeated branches only when the
replacement preserves existing behavior. If generalizing a constant would
define a new outcome, leave it for a future RED.

Keep public contracts, error behavior and test coverage intact. Avoid unrelated
cleanup. For example, two tests for different CLI commands may share process
setup. Extract that setup if it hides the behavior. Keep each command's inputs
and expected output in its own test.
