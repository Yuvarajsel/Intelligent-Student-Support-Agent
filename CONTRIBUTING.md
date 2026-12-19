# Contributing

## Repository conventions

- Put assignments under `<track>/<short-name>/`.
- Make every assignment independently installable and testable.
- Keep student instructions in the assignment's `README.md` and task
  specifications in `specs/`, one file per task.
- Keep source code in `src/`, public tests in `tests/` (one file per spec) and
  background material in `docs/`.
- Track released versions with Git tags, for example
  `ai-agents-student-support-agent-v1.0`.
- Keep reference solutions, mentor notes, rubrics, credentials and student
  submissions out of this repository.

## Adding an assignment

1. Copy an existing assignment with a similar toolchain.
2. Replace its code, specs, tests, metadata and README.
3. Add it to the table in the root README.
4. Run its documented checks from the assignment directory.
5. Open a pull request explaining the skills assessed and the expected effort.

## Pull request checklist

- Setup takes only the steps documented in the assignment README.
- Specs separate required behaviour from implementation hints.
- Existing-behaviour tests pass before students begin.
- Every failing test corresponds to a stated spec.
- A private reference solution passes every test.
- No solutions, grading details, generated files or secrets are included.
