# Executable specs

Settings for the specbyex skills. Run every command from the repository root.

## Commands

- **Check specs**: `uv run --directory backend python tests/specs/check_specs.py`: prints the number of scenarios in each `.feature` file. Compare it with the number you wrote, because a misspelled keyword can hide a scenario. It fails on invalid Gherkin and on a file with no scenarios.
- **Run scenarios**: `uv run --directory backend pytest tests/specs` for all, or add `-k test_<scenario_name>` for one, with the name in lower case and `_` for spaces. The runner can't select a file. With no `.feature` files, it exits with code 5, "no tests ran".
- **Verify everything**: `(cd backend && uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run ty check src) && (cd frontend && pnpm test && pnpm lint && pnpm typecheck)`

## Layout

- Specs: `specs/<feature>/`
- Step definitions: `backend/tests/specs/conftest.py`, and modules it imports
- Write steps as normal functions, and run async code inside them through the `portal` fixture, which can keep an agent connected between steps. `pytest-bdd` doesn't await `async def` steps. The `filterwarnings` in `backend/pyproject.toml` make such a step fail instead of passing without running.

## Workflow

- One branch and one change request per change. Branch name: `feat/<name>`.
- The change request opens as a draft holding only the spec. Its description records `Approved spec: <sha>`, and follows `docs/agents/pull-request.md` once the change is built.
- After approval, the plan goes in a parent issue, with one task issue per task. When an issue for the change already exists, use it as the parent.
- A change too big for one review is split into smaller specs.

## Git provider

GitHub, using the `gh` CLI. A change request is a pull request.

- **Open a draft change request**: `git push -u origin <branch>`, then `gh pr create --draft --title "<title>" --body-file <file>`
- **Push new commits**: `git push`
- **Read a change request**: `gh pr view <number> --json title,body,comments,headRefOid,baseRefName`
- **Update its description**: `gh pr edit <number> --body-file <file>`
- **Comment on it**: `gh pr comment <number> --body-file <file>`
- **Mark it ready for review**: `gh pr ready <number>`
- **Create an issue**: `gh issue create --title "<title>" --body-file <file>`
- **Create a task under a parent issue**: add `--parent <number>`, and `--blocked-by <numbers>` when it depends on other tasks
- **Read an issue**: `gh issue view <number> --json title,body,comments,state,parent,blockedBy,subIssues`
- **Update an issue's description**: `gh issue edit <number> --body-file <file>`
- **Close a task**: `gh issue close <number>`
- **Close the parent issue on merge**: put `Closes #<number>` in the change request description
