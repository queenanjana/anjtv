# Pulling FieldStation42 updates

anjtv is a fork of [FieldStation42](https://github.com/shane-mason/FieldStation42) (MPL-2.0, see `LICENSE`).
FS42 code stays where upstream keeps it (`fs42/`, `station_42.py`, …); anjtv code lives in `anjtv/` (REQ-001).

Pull requests here are squash merged, so upstream history isn't kept in `main`. Instead, the last upstream
commit we synced is recorded below, and updates are applied as a three-way diff from it.

- Upstream: `https://github.com/shane-mason/FieldStation42.git`, branch `main`
- Last synced commit: `c313f7dd622991a7ef58b46fa7c24d6b11037270`

## Sync
```bash
git remote add upstream https://github.com/shane-mason/FieldStation42.git   # once
git fetch upstream
OLD=c313f7dd622991a7ef58b46fa7c24d6b11037270      # "Last synced commit" above
git diff --binary "$OLD" upstream/main | git apply -3 --index
git status                                         # resolve any conflicts, then run the tests
git rev-parse upstream/main                        # put this in "Last synced commit" above
```
- anjtv replaces upstream's `.github/workflows/unit_tests.yml` with `tests.yml` (Python 3.11+); drop upstream changes to the old file.
- Do it on a task branch, like any other change, and say in the PR which upstream commits it brings in.
