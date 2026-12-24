"""Noninteractive CLI with atomic, no-clobber output publication."""

import argparse
import os
from pathlib import Path
import sys
import tempfile

from .parsers import detect_stack, forbidden
from .templates import compile_markdown, has_mismatch


def _destination(root: Path, output: Path) -> Path:
    candidate = output if output.is_absolute() else root / output
    if forbidden(candidate) or ".." in candidate.parts:
        raise ValueError("Output must not use excluded paths or '..'.")
    parent = candidate.parent.resolve(strict=True)
    if not parent.is_relative_to(root) or forbidden(parent):
        raise ValueError("Output must stay inside the project directory.")
    if candidate.suffix.lower() != ".md":
        raise ValueError("Output must be a Markdown (.md) file.")
    return parent / candidate.name


def _publish(destination: Path, content: str) -> None:
    """Publish a complete file without replacing any existing path or symlink."""
    fd, name = tempfile.mkstemp(prefix=".stack2rules-", dir=destination.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if os.name == "posix":
            # mkstemp creates owner-only files; use the permissions a new file gets.
            mask = os.umask(0)
            os.umask(mask)
            temporary.chmod(0o666 & ~mask)
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate CLAUDE.md or AGENTS.md from local project manifests without prompts."
    )
    parser.add_argument("--dir", type=Path, default=Path.cwd(),
                        help="project directory (default: current directory)")
    parser.add_argument("--target", choices=("claude", "codex"), default="claude",
                        help="coding assistant (default: claude)")
    parser.add_argument("--output", type=Path,
                        help="new .md file inside the project (default: CLAUDE.md "
                             "for claude, AGENTS.md for codex)")
    args = parser.parse_args(argv)
    try:
        detection = detect_stack(args.dir)
        root = args.dir.resolve(strict=True)
        filename = "AGENTS.md" if args.target == "codex" else "CLAUDE.md"
        output = args.output if args.output is not None else Path(filename)
        destination = _destination(root, output)
        for warning in detection.warnings:
            print(f"stack2rules: warning: {warning}", file=sys.stderr)
        if has_mismatch(detection.package_managers):
            print("stack2rules: warning: package manager signals disagree; see the "
                  "Package manager section of the output.", file=sys.stderr)
        _publish(destination, compile_markdown(detection.technologies,
                                               detection.package_managers))
    except FileExistsError:
        print("stack2rules: output already exists; choose another --output or "
              "move the existing file first.", file=sys.stderr)
        return 1
    except (OSError, ValueError, RuntimeError):
        # Do not echo OS errors or supplied paths, which may contain secrets.
        print("stack2rules: cannot generate output. Check --dir, permissions and "
              "--output (a new .md file within the project, with an existing "
              "parent directory). Git/.env paths are excluded; the output "
              "filesystem must support hard links.", file=sys.stderr)
        return 1
    print("stack2rules: created Markdown context. Detected: "
          + (", ".join(detection.technologies) or "no supported technologies"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
