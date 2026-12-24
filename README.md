# stack2rules

Generate stack-specific `CLAUDE.md` (Claude Code) or `AGENTS.md` (Codex)
by running one command in a project root.
No prompts, accounts, API calls, telemetry, or runtime dependencies.

**Release status:** [v1.0.0 is available](https://github.com/Shadowsama20/stack2rules/releases/tag/v1.0.0)
with an installable wheel and source archive. Also available on [PyPI](https://pypi.org/project/stack2rules/).
Codex targeting is currently unreleased; use a source checkout to try it.
This is an independent community tool, not an Anthropic or OpenAI product.
See the [validation record](VALIDATION.md) for checks actually run.

Start with the [examples](examples/README.md), [contribution guide](CONTRIBUTING.md)
or [release instructions](RELEASE.md).

Requires **Python 3.11+**. Parsing uses standard-library `json`, `re` and
`tomllib`. Setuptools is a **build-time** dependency only, as required by the
`setuptools.build_meta` packaging backend.

## Install and run

Install the published package into an activated Python 3.11+ virtual environment:

```sh
python -m pip install stack2rules
stack2rules --help
```


From this tool's source directory, preferably inside a virtual environment:

```sh
python -m venv .venv
# Activate: source .venv/bin/activate (macOS/Linux)
# Or: .venv\Scripts\Activate.ps1 (Windows PowerShell)
python -m pip install -e .
cd /path/to/your/project
stack2rules
```

This creates `CLAUDE.md` in the current directory. Nothing is executed from the
scanned project. The tool never asks questions.

```sh
stack2rules --dir /path/to/project
stack2rules --dir /path/to/project --output CLAUDE.generated.md
python -m stack2rules.cli --help
```

### Choose an assistant (unreleased)

```sh
stack2rules --target claude        # CLAUDE.md (same as the default)
stack2rules --target codex         # AGENTS.md
stack2rules --target codex --dir /path/to/project
stack2rules --target codex --output AGENTS.preview.md
```

Both targets generate the same deterministic, curated Markdown. To generate
files for both assistants, run the first two commands separately. An explicit
`--output` overrides the target filename, but custom filenames are not
automatically discovered by Codex unless configured as fallback names.

Codex reads `AGENTS.md` from the repository root and along the path to its
working directory. An `AGENTS.override.md` takes priority in the same directory;
closer guidance can override broader guidance. The default combined instruction
budget is 32 KiB. Stack2rules does not read or modify overrides, global assistant
configuration, or existing instruction files. Restart Codex from the intended
project directory after generation. See the [official Codex instructions guide](https://developers.openai.com/codex/guides/agents-md)
and [Claude Code instructions guide](https://code.claude.com/docs/en/memory).
Review generated guidance before using it; it is not an enforced security policy.

Relative output paths resolve against `--dir`, not the invoking directory.
Absolute output paths are accepted inside the project. The parent must already
exist, the extension must be `.md`, and `..` components are rejected. Existing
files and symlinks are never overwritten, even on repeat runs. Generate a new
filename to review changes or move the previous file before regeneration.

## See the result

For the mixed-stack PowerShell test (13 technology sections plus overwrite
protection), run `& .\scripts\test-demo.ps1 -KeepProject` from your source
checkout after installing stack2rules. It prints the temporary output path
for inspection. Omit `-KeepProject` to clean up its temporary files afterward.

The [Next.js example](examples/nextjs/CLAUDE.example.md) includes dedicated
Next.js, React, Tailwind CSS and TypeScript guidance. For example:

```markdown
## Next.js

- Inspect the installed Next.js version and router before editing: preserve App Router or Pages Router conventions.
- For App Router, keep components on the server by default and use 'use client' only at interactive boundaries; never expose server secrets to clients.
```

There are also complete [Django](examples/django/CLAUDE.example.md) and
[React + FastAPI](examples/fullstack/CLAUDE.example.md) examples. These use
synthetic manifests; no example dependencies need to be installed.

```sh
stack2rules --dir examples/nextjs --output CLAUDE.preview.md
python scripts/check_examples.py
```

## Detection

| Root file | Fields inspected for dependencies |
| --- | --- |
| `package.json` | dependencies, devDependencies, peerDependencies, optionalDependencies |
| `requirements.txt` | Named requirements, extras, version constraints and named direct references |
| `pyproject.toml` | PEP 621 dependencies/extras, dependency-groups, Poetry dependencies and groups |

Supported rules: Python, Node.js, FastAPI, Django, Pandas, React, Next.js,
Tailwind CSS, TypeScript, Vue, Express, Vitest, Flask, SQLAlchemy, pytest,
Pydantic and NumPy. Python dependency names are normalized case-insensitively,
with dots, underscores and hyphens treated equivalently.

### Package manager

When a root `package.json` is present, stack2rules also checks which package
manager the repository uses, so the generated file can say so instead of
leaving the agent to guess:

| Signal | What is checked |
| --- | --- |
| Lockfiles | Presence of `pnpm-lock.yaml`, `yarn.lock`, `package-lock.json`, `npm-shrinkwrap.json`, `bun.lock` or `bun.lockb` (names only; contents are never read) |
| README | Command lines such as `npm test` or `pnpm install` in the first root README found (`README.md`, `README.markdown`, `README.rst`, `README.txt`, `README`) |
| CI | Command lines in `.github/workflows/*.yml` and `*.yaml` (up to 50 files; comment lines ignored) |

The output gains a **Package manager** section that names the manager the
lockfile indicates. When the README or CI commands use a different one, it adds
a `Mismatch:` line telling the agent to follow the lockfile, point out the
outdated instructions and ask before editing them, rather than silently picking
one. Several lockfiles, or no lockfile with disagreeing instructions, also get
a `Mismatch:` line that asks the agent to check with the user. The CLI prints a
warning when a mismatch is flagged. Global tool installs such as
`npm install -g pnpm` are not counted. Only the package manager names
`npm`, `pnpm`, `yarn` and `bun` are rendered; README and workflow text is never
copied into the output. With no lockfile and no commands, nothing is added.

Detection reports declared packages, including optional and development groups;
environment markers are not evaluated. Framework versions are not inferred.
Rules explicitly direct assistants to inspect installed versions before using
version-specific APIs. Unknown packages and sensitive metadata are ignored.
An empty project still receives general engineering and privacy guidance.

## Safety and limitations

- Reads the three manifest filenames above in the chosen root. Only when a
  root `package.json` exists does it also read one root README and the GitHub
  Actions workflow files, for package manager commands. It checks lockfile
  names without opening them, and never walks other directories, `.git`,
  `node_modules`, virtual environments or monorepo children. Run separately in
  each workspace/package to detect its stack.
- Explicitly excludes `.git` and `.env*` path components. Manifest symlinks,
  devices, directories and files over 1 MiB are skipped; the same limits apply
  to the README and workflow files.
- Does not inspect `.env`, lockfile contents, scripts, credentials or private-key
  files. JSON/TOML manifests, the README and workflow files are parsed in
  memory, but only allowlisted dependency and package manager names are used. Secret keys/values, URLs and arbitrary text are never rendered
  or echoed in parser diagnostics.
- Files must be UTF-8, or UTF-16 with a byte order mark. Malformed JSON/TOML,
  other encodings, unavailable files and excessive nesting
  are skipped with sanitized warnings; missing manifests are normal.
- Never follows requirements `-r`/`-c` includes, editable paths or bare URLs,
  evaluates dynamic Python metadata, or fetches remote dependencies.
- Writes to a temporary file, flushes it, then atomically publishes using a
  no-clobber hard link. Existing destinations are preserved. Local filesystems
  supporting hard links are required; there is no unsafe overwrite fallback.
  Temporary files are removed after success or handled errors.
- Assumes the project directory is not concurrently modified by an adversarial
  process. This is a local developer utility, not a filesystem security sandbox.

Exit codes: `0` generated; `1` unsafe/unavailable path, existing output or write
failure; `2` invalid command-line arguments. Skipped manifests alone do not fail
generation. Output is deterministic, UTF-8 Markdown without timestamps or paths.

## Architecture and testing

- `cli.py`: arguments, output validation and safe publication.
- `parsers.py`: bounded reads, dependency-name and package manager detection.
- `templates.py`: curated rules and deterministic Markdown compilation.
- `tests/test_stack2rules.py`: standard-library regression tests.
- `tests/test_package_managers.py`: lockfile naming and README/CI mismatch flags.

After installation:

```sh
python -m unittest discover -s tests -v
python scripts/check_examples.py
```

To add a framework, register its exact package name in the appropriate parser
mapping, add the corresponding `RULES` entry, and cover detection in tests.

Offline installation is possible when a compatible setuptools is already
available in the active environment:

```sh
python -m pip install --no-index --no-build-isolation --no-deps -e .
```

The included [GitHub Actions workflow](.github/workflows/ci.yml) is configured
for Python 3.11–3.14 on Linux, macOS and Windows. It runs tests with and without
site packages, checks both targets against examples, builds a wheel and tests both targets
in an isolated install.
See the [Actions page](https://github.com/Shadowsama20/stack2rules/actions) for
the current results. Actions are pinned to commit SHAs, use a read-only
token and do not publish packages.

## Contributing and license

See [CONTRIBUTING.md](CONTRIBUTING.md) for setup, testing and framework additions.
Distributed under the [MIT license](LICENSE). See [CHANGELOG.md](CHANGELOG.md)
for release notes and [RELEASE.md](RELEASE.md) for the tag-based release steps.
