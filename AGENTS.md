## Agent skills

### Issue tracker

New specs, plans, and tasks live in GitHub Issues for `chaipawn/ch-ai-news-feed`, managed with the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Pull requests

Write PR bodies with the template in `docs/agents/pull-request.md`.

### Frontend

Before any work in `frontend/`, read both skills, with the pages they point to for the task:

- The [shadcn/ui skill](https://github.com/shadcn-ui/ui/blob/main/skills/shadcn/SKILL.md) and its [`rules/ui-sdk.md`](https://github.com/shadcn-ui/ui/blob/main/skills/shadcn/rules/ui-sdk.md)
- `frontend/node_modules/@ui-sdk/core/skills/ui-sdk/SKILL.md`, which matches the installed version. Run `pnpm install` in `frontend/` if it is missing

## Executable specs

Behavior is specified in `specs/**/*.feature`. Approved `.feature` files are locked: changing one needs the user's approval. Commands and workflow are in `docs/specbyex.md`, which takes priority over other instructions about specs, plans, branches, and change requests.
