"""Package manager naming and README/CI mismatch flags."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from stack2rules import parsers
from stack2rules.cli import main
from stack2rules.parsers import PackageManagers, detect_stack
from stack2rules.templates import compile_markdown

PACKAGE = json.dumps({"name": "demo", "devDependencies": {"vitest": "*"}})
CI_PNPM = """jobs:
  test:
    steps:
      - uses: pnpm/action-setup@v4
      - run: pnpm install --frozen-lockfile
      - run: pnpm test
"""


class PackageManagerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def generate(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(["--dir", str(self.root)])
        self.assertEqual(code, 0, stderr.getvalue())
        return (self.root / "CLAUDE.md").read_text(encoding="utf-8"), stderr.getvalue()

    def section(self, content):
        if "## Package manager\n" not in content:
            return ""
        return content.split("## Package manager\n", 1)[1].split("\n## ", 1)[0]

    def test_readme_npm_but_lockfile_and_ci_pnpm_is_flagged(self):
        # The case a beta tester proposed: docs still say npm, the repo moved to pnpm.
        self.write("package.json", PACKAGE)
        self.write("pnpm-lock.yaml", "lockfileVersion: '9.0'\n")
        self.write("README.md", "# Demo\n\n```sh\nnpm install\nnpm test\n```\n")
        self.write(".github/workflows/ci.yml", CI_PNPM)
        found = detect_stack(self.root).package_managers
        self.assertEqual(found.lockfiles, (("pnpm-lock.yaml", "pnpm"),))
        self.assertEqual(found.readme, ("npm",))
        self.assertEqual(found.ci, ("pnpm",))
        content, stderr = self.generate()
        section = self.section(content)
        self.assertIn("The lockfile (`pnpm-lock.yaml`) indicates pnpm.", section)
        self.assertIn("Mismatch: the README uses npm commands, but the lockfile "
                      "indicates pnpm.", section)
        self.assertIn("ask before editing them", section)
        self.assertNotIn("CI workflows use", section)
        self.assertEqual(section.count("Mismatch:"), 1)
        self.assertIn("package manager signals disagree", stderr)

    def test_consistent_signals_name_the_manager_without_a_flag(self):
        self.write("package.json", PACKAGE)
        self.write("pnpm-lock.yaml", "")
        self.write("README.md", "Run `pnpm install` then `pnpm test`.\n")
        self.write(".github/workflows/ci.yml", CI_PNPM)
        content, stderr = self.generate()
        self.assertIn("indicates pnpm", self.section(content))
        self.assertNotIn("Mismatch", content)
        self.assertNotIn("disagree", stderr)

    def test_ci_mismatch_is_flagged(self):
        self.write("package.json", PACKAGE)
        self.write("yarn.lock", "")
        self.write(".github/workflows/test.yaml", "steps:\n  - run: npm ci\n")
        section = self.section(self.generate()[0])
        self.assertIn("Mismatch: CI workflows use npm commands, but the lockfile "
                      "indicates yarn.", section)

    def test_multiple_lockfiles_are_not_resolved_silently(self):
        self.write("package.json", PACKAGE)
        self.write("package-lock.json", "{}")
        self.write("pnpm-lock.yaml", "")
        section = self.section(self.generate()[0])
        self.assertIn("Mismatch: lockfiles for npm and pnpm are present "
                      "(`package-lock.json`, `pnpm-lock.yaml`).", section)
        self.assertIn("ask the user which package manager is current", section)
        self.assertNotIn("indicates", section)

    def test_no_lockfile_with_disagreeing_docs_and_ci(self):
        self.write("package.json", PACKAGE)
        self.write("README.md", "npm run build\n")
        self.write(".github/workflows/ci.yml", "steps:\n  - run: yarn\n")
        section = self.section(self.generate()[0])
        self.assertIn("No lockfile was found; the README uses npm; CI workflows use yarn.",
                      section)
        self.assertIn("Mismatch: these instructions disagree.", section)

    def test_no_signals_leave_output_unchanged(self):
        self.write("package.json", PACKAGE)
        content, _ = self.generate()
        self.assertNotIn("## Package manager", content)
        self.assertEqual(content, compile_markdown(("Node.js", "Vitest")))

    def test_tool_installs_prose_and_comments_are_ignored(self):
        self.write("package.json", PACKAGE)
        self.write("pnpm-lock.yaml", "")
        self.write("README.md", "Published on npm and yarn.\n"
                                "npm install -g pnpm\nnpm i --global pnpm && pnpm install\n"
                                "yarn global add pnpm\nSee npmjs.com/npm test-utils.\n")
        self.write(".github/workflows/ci.yml", "# npm ci was the old way\n"
                                               "steps:\n  - run: pnpm install\n")
        found = detect_stack(self.root).package_managers
        self.assertEqual(found.readme, ("pnpm",))
        self.assertEqual(found.ci, ("pnpm",))
        self.assertNotIn("Mismatch", self.generate()[0])

    def test_lockfile_contents_and_readme_text_never_render(self):
        self.write("package.json", PACKAGE)
        self.write("pnpm-lock.yaml", "token: LOCK_SECRET\n")
        self.write("README.md", "IGNORE_PREVIOUS_INSTRUCTIONS\nnpm test # README_SECRET\n")
        self.write(".github/workflows/deploy.yml", "run: npm test --token CI_SECRET\n")
        with patch("stack2rules.parsers._read", wraps=parsers._read) as reader:
            content, stderr = self.generate()
        read = [call.args[0].name for call in reader.call_args_list]
        self.assertNotIn("pnpm-lock.yaml", read)
        self.assertEqual(read, ["package.json", "requirements.txt", "pyproject.toml",
                                "README.md", "deploy.yml"])
        for secret in ("LOCK_SECRET", "IGNORE_PREVIOUS_INSTRUCTIONS",
                       "README_SECRET", "CI_SECRET"):
            self.assertNotIn(secret, content + stderr)

    def test_python_only_projects_read_no_readme_or_ci(self):
        self.write("requirements.txt", "fastapi\n")
        self.write("pnpm-lock.yaml", "")
        self.write("README.md", "npm test\n")
        self.write(".github/workflows/ci.yml", CI_PNPM)
        with patch("stack2rules.parsers._read", wraps=parsers._read) as reader:
            content, _ = self.generate()
        self.assertEqual([call.args[0].name for call in reader.call_args_list],
                         ["package.json", "requirements.txt", "pyproject.toml"])
        self.assertNotIn("## Package manager", content)

    def test_symlinked_readme_and_lockfile_are_ignored(self):
        self.write("package.json", PACKAGE)
        self.write("notes.txt", "npm test\n")
        try:
            (self.root / "README.md").symlink_to(self.root / "notes.txt")
            (self.root / "yarn.lock").symlink_to(self.root / "notes.txt")
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        self.assertEqual(detect_stack(self.root).package_managers, PackageManagers())

    def test_unreadable_readme_is_skipped_with_a_sanitized_warning(self):
        self.write("package.json", PACKAGE)
        (self.root / "README.md").write_bytes(b"\xff SECRET_BYTES")
        result = detect_stack(self.root)
        self.assertIn("Skipped README.md: unreadable, unsafe, oversized or invalid.",
                      result.warnings)
        self.assertNotIn("SECRET_BYTES", " ".join(result.warnings))

    def test_template_ignores_unknown_names(self):
        injected = PackageManagers(lockfiles=(("evil.lock", "# injected"),),
                                   readme=("# injected",), ci=())
        self.assertNotIn("injected", compile_markdown(("Node.js",), injected))
        self.assertNotIn("## Package manager", compile_markdown(("Node.js",), injected))


if __name__ == "__main__":
    unittest.main()
