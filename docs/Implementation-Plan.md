# Plan

Make direct commits and pushes to `main` the Northstar default so routine work can ship without a feature branch.

## Scope
- In: Northstar contributor instructions, detached worktrees and the shared ledger.
- Out: Global skills, other repositories, existing feature branches and GitHub settings.

## Action items
- [x] Check the worktrees, `origin/main`, contributor guidance and test scope.
- [ ] Claim the workflow change in `ledger.md` and push the claim directly to `main`.
- [ ] Set the default in `AGENTS.md` and link to it from `README.md`.
- [ ] Cover detached worktrees, explicit branch requests and concurrent changes without publishing unrelated commits.
- [ ] Record the outcome in the ledger and check the staged Markdown with `git diff --cached --check`. No test files need changes because this affects contributor instructions only.
- [ ] Push directly and compare the remote `main` revision with the final commit.

## Open questions
- None.
