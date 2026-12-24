# Changelog

## Unreleased

- Name the Node.js package manager from root lockfile names (pnpm, yarn, npm,
  bun) in a new Package manager section, and add a `Mismatch:` line when the
  README or GitHub Actions workflow commands use a different one, or when
  several lockfiles are present, instead of choosing silently. Lockfile
  contents are never read; only allowlisted manager names are rendered.
- Add `--target codex` to generate native `AGENTS.md` offline; preserve
  `CLAUDE.md` as the default and retain explicit `--output` behavior.
- Check both targets in regression, example and isolated wheel tests.
- Release and PyPI workflows publish any version from a matching `vX.Y.Z` tag
  instead of being hardcoded to 1.0.0.
- CI runs once per pull request (pushes test `main` only).
- Generated files use normal permissions instead of being readable only by their owner.
- Read UTF-16 `requirements.txt` files, which Windows PowerShell 5.1 writes for
  `pip freeze > requirements.txt`, and requirements continued with a backslash.

## 1.0.0 — 2026-11-09

- Detect supported Node.js and Python technologies from root-level manifests.
- Generate deterministic, framework-specific `CLAUDE.md` guidance offline.
- Skip invalid, oversized and unsafe manifests with sanitized diagnostics.
- Preserve existing files using atomic, no-clobber output publication.
- Include an MIT license, contribution guide, CLI regression tests, reproducible
  examples and a GitHub Actions test/build workflow.

GitHub release published with a wheel, source archive and checksums.
Published to PyPI on 2026-11-10 using the same verified release assets.
Downstream adoption is not claimed.
