# Release process

[v1.0.0](https://github.com/Shadowsama20/stack2rules/releases/tag/v1.0.0) was
published on 2026-11-09 with a wheel, source archive and SHA-256 checksums.
See VALIDATION.md for the tested commit and hosted results.

## Repeat the tests

From an activated source checkout:

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
python scripts/check_examples.py
python -m pip wheel --no-deps --wheel-dir dist .
python scripts/check_wheel.py
```

On PowerShell, also run `& .\scripts\test-demo.ps1 -KeepProject`.

## Publish a new version

Releases are driven by tags. For version `X.Y.Z`:

1. On a branch, set `version = "X.Y.Z"` in `pyproject.toml`, add a
   `## X.Y.Z — YYYY-MM-DD` heading to `CHANGELOG.md` and write the release notes
   in `docs/releases/vX.Y.Z.md`. Merge the change to `main` after CI passes.
2. Tag the merged commit on `main` and push the tag:

   ```sh
   git checkout main && git pull
   git tag vX.Y.Z
   git push origin vX.Y.Z
   ```

3. `.github/workflows/release.yml` then checks that the tag matches the package
   version, the changelog heading and release notes exist, and the tagged commit
   is on `main`. It runs the tests and example checks, builds the wheel and source
   archive, tests the wheel in a clean environment, and creates the GitHub
   release with both files and `SHA256SUMS.txt`. It refuses to run if the
   release already exists; existing assets are never replaced.
4. When that workflow succeeds, `.github/workflows/pypi.yml` downloads the
   release assets, verifies them against the release's `SHA256SUMS.txt` and
   publishes them to PyPI.

Never move or reuse a published tag. If a step fails, read the workflow log,
fix the cause in a new commit and release it under a new patch version.

## PyPI publication

Version 1.0.0 was published on 2026-11-10 at
https://pypi.org/project/stack2rules/1.0.0/.

PyPI uses Trusted Publishing with owner `Shadowsama20`, repository
`stack2rules`, workflow `pypi.yml` and environment `pypi`; no API token is
stored. Keep that workflow file name and environment name, or update the
publisher on PyPI first.

To retry a PyPI upload for an existing GitHub release, run the **Publish to
PyPI** workflow manually from `main` with the tag, for example `vX.Y.Z`. Files
already on PyPI are skipped, so a partly failed upload can resume, but PyPI
never lets a published file be replaced.
