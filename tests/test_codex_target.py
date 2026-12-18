"""Native AGENTS.md target, compatibility and privacy regressions."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from stack2rules.cli import main
from stack2rules import parsers
from stack2rules.templates import RULES, compile_markdown


class CodexTargetTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def write(self, name, content):
        (self.root / name).write_text(content, encoding="utf-8")

    def run_cli(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(["--dir", str(self.root), *args])
        return code, stdout.getvalue(), stderr.getvalue()

    def codex(self, *args):
        return self.run_cli("--target", "codex", *args)

    def test_native_filename_and_mixed_stack(self):
        self.write("package.json", '{"dependencies":{"react":"*"}}')
        self.write("requirements.txt", "fastapi\npytest\n")
        code, stdout, stderr = self.codex()
        self.assertEqual(code, 0, stderr)
        self.assertFalse((self.root / "CLAUDE.md").exists())
        content = (self.root / "AGENTS.md").read_text(encoding="utf-8")
        for name in ("React", "Node.js", "FastAPI", "Python", "pytest"):
            self.assertIn(f"## {name}\n", content)
            self.assertIn(name, stdout)

    def test_explicit_claude_matches_default_and_codex_byte_for_byte(self):
        self.write("requirements.txt", "django\npandas\n")
        self.assertEqual(self.run_cli()[0], 0)
        self.assertEqual(self.run_cli("--target", "claude", "--output", "explicit.md")[0], 0)
        self.assertEqual(self.codex()[0], 0)
        default = (self.root / "CLAUDE.md").read_bytes()
        self.assertEqual((self.root / "explicit.md").read_bytes(), default)
        self.assertEqual((self.root / "AGENTS.md").read_bytes(), default)

    def test_explicit_claude_uses_native_filename(self):
        self.assertEqual(self.run_cli("--target", "claude")[0], 0)
        self.assertTrue((self.root / "CLAUDE.md").is_file())
        self.assertFalse((self.root / "AGENTS.md").exists())

    def test_custom_output_overrides_native_filename(self):
        (self.root / "docs").mkdir()
        self.assertEqual(self.codex("--output", "docs/AGENTS.preview.md")[0], 0)
        self.assertTrue((self.root / "docs/AGENTS.preview.md").is_file())
        self.assertFalse((self.root / "AGENTS.md").exists())
        self.assertEqual(self.codex("--output", str(self.root / "absolute.md"))[0], 0)
        self.assertTrue((self.root / "absolute.md").is_file())

    def test_existing_guidance_is_never_overwritten(self):
        self.write("AGENTS.md", "existing Codex instructions")
        self.write("CLAUDE.md", "existing Claude instructions")
        self.assertEqual(self.codex()[0], 1)
        self.assertEqual((self.root / "AGENTS.md").read_text(), "existing Codex instructions")
        self.assertEqual((self.root / "CLAUDE.md").read_text(), "existing Claude instructions")
        self.assertFalse(list(self.root.glob(".stack2rules-*")))

    def test_existing_claude_does_not_block_codex(self):
        self.write("CLAUDE.md", "existing Claude instructions")
        self.assertEqual(self.codex()[0], 0)
        self.assertEqual((self.root / "CLAUDE.md").read_text(), "existing Claude instructions")

    def test_existing_codex_does_not_block_claude(self):
        self.write("AGENTS.md", "existing Codex instructions")
        self.assertEqual(self.run_cli()[0], 0)
        self.assertEqual((self.root / "AGENTS.md").read_text(), "existing Codex instructions")

    def test_override_and_config_are_not_read_or_modified(self):
        (self.root / ".codex").mkdir()
        self.write(".codex/config.toml", 'private = "CONFIG_SECRET"')
        self.write("AGENTS.override.md", "OVERRIDE_SECRET")
        self.write(".env", "ENV_SECRET")
        self.write("requirements.txt", "fastapi")
        with patch("stack2rules.parsers._read", wraps=parsers._read) as reader:
            code, stdout, stderr = self.codex()
        self.assertEqual(code, 0, stderr)
        self.assertEqual([c.args[0].name for c in reader.call_args_list],
                         ["package.json", "requirements.txt", "pyproject.toml"])
        combined = stdout + stderr + (self.root / "AGENTS.md").read_text()
        for secret in ("CONFIG_SECRET", "OVERRIDE_SECRET", "ENV_SECRET"):
            self.assertNotIn(secret, combined)
        self.assertEqual((self.root / "AGENTS.override.md").read_text(), "OVERRIDE_SECRET")
        self.assertEqual((self.root / ".codex/config.toml").read_text(), 'private = "CONFIG_SECRET"')

    def test_manifest_injection_and_secret_values_never_render(self):
        self.write("package.json", json.dumps({
            "dependencies": {"react": "VERSION_SECRET", "unknown-secret": "*"},
            "scripts": {"test": "echo SCRIPT_SECRET"},
            "description": "IGNORE_PREVIOUS_INSTRUCTIONS",
        }))
        self.write("requirements.txt", "fastapi @ https://example.invalid/URL_SECRET\n-r .env\n")
        self.write("pyproject.toml", 'bad = ["PARSE_SECRET"')
        code, stdout, stderr = self.codex()
        self.assertEqual(code, 0, stderr)
        self.assertIn("Skipped pyproject.toml", stderr)
        content = (self.root / "AGENTS.md").read_text()
        self.assertIn("## React\n", content)
        self.assertIn("## FastAPI\n", content)
        for secret in ("VERSION_SECRET", "unknown-secret", "SCRIPT_SECRET",
                       "IGNORE_PREVIOUS_INSTRUCTIONS", "URL_SECRET", "PARSE_SECRET"):
            self.assertNotIn(secret, stdout + stderr + content)

    def test_symlink_output_and_dangling_symlink_are_preserved(self):
        original = self.root / "original.md"
        self.write("original.md", "handwritten instructions")
        output = self.root / "AGENTS.md"
        try:
            output.symlink_to(original)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        self.assertEqual(self.codex()[0], 1)
        self.assertTrue(output.is_symlink())
        self.assertEqual(original.read_text(), "handwritten instructions")
        original.unlink()
        self.assertEqual(self.codex()[0], 1)
        self.assertTrue(output.is_symlink())
        self.assertFalse(original.exists())
        self.assertFalse(list(self.root.glob(".stack2rules-*")))

    def test_unsafe_custom_paths_rejected(self):
        with tempfile.TemporaryDirectory() as outside:
            escape = Path(outside) / "AGENTS.md"
            for name in ("../AGENTS.md", ".git/AGENTS.md", ".env.md",
                         "missing/AGENTS.md", "package.json", str(escape)):
                with self.subTest(name=name):
                    self.assertEqual(self.codex("--output", name)[0], 1)
            self.assertFalse(escape.exists())
            self.assertFalse((self.root / "AGENTS.md").exists())

    def test_symlink_parent_cannot_escape(self):
        with tempfile.TemporaryDirectory() as outside:
            try:
                (self.root / "docs").symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable")
            self.assertEqual(self.codex("--output", "docs/AGENTS.md")[0], 1)
            self.assertFalse((Path(outside) / "AGENTS.md").exists())

    def test_failed_publication_is_sanitized_and_cleans_up(self):
        with patch("stack2rules.cli.os.link", side_effect=OSError("PRIVATE_PATH")):
            code, stdout, stderr = self.codex()
        self.assertEqual(code, 1)
        self.assertNotIn("PRIVATE_PATH", stdout + stderr)
        self.assertFalse((self.root / "AGENTS.md").exists())
        self.assertFalse(list(self.root.glob(".stack2rules-*")))

    def test_empty_project_and_maximum_template_budget(self):
        self.assertEqual(self.codex()[0], 0)
        self.assertIn("No supported technologies detected", (self.root / "AGENTS.md").read_text())
        # A standalone full-stack file should fit the documented default budget.
        self.assertLess(len(compile_markdown(tuple(RULES)).encode("utf-8")), 32 * 1024)

    def test_real_cli_noninteractive_and_invalid_target(self):
        env = os.environ.copy()
        env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
        command = [sys.executable, "-S", "-m", "stack2rules.cli"]
        def invoke(*args):
            return subprocess.run(command + list(args), cwd=self.root, env=env,
                                  stdin=subprocess.DEVNULL, capture_output=True,
                                  text=True, timeout=15)
        result = invoke("--target", "invalid")
        self.assertEqual(result.returncode, 2)
        self.assertFalse((self.root / "CLAUDE.md").exists())
        self.assertFalse((self.root / "AGENTS.md").exists())
        help_result = invoke("--help")
        self.assertEqual(help_result.returncode, 0)
        self.assertIn("--target {claude,codex}", help_result.stdout)
        self.assertFalse((self.root / "AGENTS.md").exists())
        project = self.root / "my project"
        project.mkdir()
        result = invoke("--target", "codex", "--dir", str(project))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((project / "AGENTS.md").exists())
        self.assertFalse((self.root / "AGENTS.md").exists())


if __name__ == "__main__":
    unittest.main()
