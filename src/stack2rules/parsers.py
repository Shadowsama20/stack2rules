"""Bounded manifest inspection plus package manager signals; never import project code."""

import codecs
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import stat
import tomllib

MAX_BYTES = 1_048_576
MANIFESTS = ("package.json", "requirements.txt", "pyproject.toml")
NODE_PACKAGES = {
    "react": "React", "react-dom": "React", "next": "Next.js",
    "tailwindcss": "Tailwind CSS", "typescript": "TypeScript",
    "vue": "Vue", "express": "Express", "vitest": "Vitest",
}
PYTHON_PACKAGES = {
    "fastapi": "FastAPI", "django": "Django", "pandas": "Pandas",
    "flask": "Flask", "sqlalchemy": "SQLAlchemy", "pytest": "pytest",
    "pydantic": "Pydantic", "numpy": "NumPy",
}
REQUIREMENT = re.compile(
    r"^([A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)"
    r"(?=\s*(?:\[|[<>=!~;@(#]|$))"
)


# Lockfiles are matched by exact name only; their contents are never read.
LOCKFILES = (
    ("bun.lock", "bun"), ("bun.lockb", "bun"),
    ("npm-shrinkwrap.json", "npm"), ("package-lock.json", "npm"),
    ("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"),
)
READMES = ("README.md", "README.markdown", "README.rst", "README.txt", "README")
WORKFLOW_DIR = (".github", "workflows")
MAX_WORKFLOWS = 50
# A package manager word followed by a project subcommand, e.g. "npm test".
COMMAND = re.compile(
    r"(?<![\w./@-])(npm|pnpm|yarn|bun)\s+"
    r"(install|i|ci|add|remove|run|run-script|test|t|start|build|dev|lint|exec|dlx|x)"
    r"(?![\w-])"
)
BARE_YARN = re.compile(r"(?:^|run:|\$)\s*yarn\s*$")  # "yarn" alone installs
GLOBAL_INSTALL = re.compile(r"(?:^|\s)(?:-g|--global|global)(?=\s|$)")


@dataclass(frozen=True)
class PackageManagers:
    """Allowlisted package manager names only; raw text never leaves the parser."""
    lockfiles: tuple[tuple[str, str], ...] = ()
    readme: tuple[str, ...] = ()
    ci: tuple[str, ...] = ()


@dataclass(frozen=True)
class Detection:
    technologies: tuple[str, ...]
    warnings: tuple[str, ...]
    package_managers: PackageManagers = PackageManagers()


def forbidden(path: Path) -> bool:
    """Exclude secret and Git paths, including explicitly supplied roots."""
    return any(
        part.lower() == ".git" or part.lower().startswith(".env")
        for part in path.parts
    )


def _read(path: Path) -> str:
    """Reject links, devices, directories and oversized inputs before reading."""
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_BYTES:
        raise ValueError("unsafe input")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(path, flags)
    with os.fdopen(fd, "rb") as stream:
        after = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(after.st_mode)
            or (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino)
            or after.st_size > MAX_BYTES
        ):
            raise ValueError("unsafe input")
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("oversized input")
    # Windows PowerShell 5.1 writes UTF-16 for "pip freeze > requirements.txt".
    utf16 = raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE))
    return raw.decode("utf-16" if utf16 else "utf-8-sig")


def _mapping(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _names(value: object) -> set[str]:
    """Read named requirements only; URLs, options and includes are ignored."""
    found = set()
    if isinstance(value, list):
        for item in value:
            if isinstance(item, str) and (match := REQUIREMENT.match(item.strip())):
                found.add(re.sub(r"[-_.]+", "-", match[1]).lower())
    return found


def _python_dependencies(data: dict) -> set[str]:
    project = _mapping(data.get("project"))
    names = _names(project.get("dependencies"))
    for group in _mapping(project.get("optional-dependencies")).values():
        names.update(_names(group))
    for group in _mapping(data.get("dependency-groups")).values():
        names.update(_names(group))
    poetry = _mapping(_mapping(data.get("tool")).get("poetry"))
    tables = [poetry.get("dependencies"), poetry.get("dev-dependencies")]
    for group in _mapping(poetry.get("group")).values():
        tables.append(_mapping(group).get("dependencies"))
    for table in tables:
        names.update(_names(list(_mapping(table))))
    return names


def _commands(source: str, *, yaml: bool = False) -> set[str]:
    """Return package managers used as project commands in the given text."""
    found = set()
    for line in source.splitlines():
        if yaml and line.lstrip().startswith("#"):
            continue
        if BARE_YARN.search(line.strip().lstrip("-").strip()):
            found.add("yarn")
        for match in COMMAND.finditer(line):
            rest = line[match.end():].split("&&")[0].split(";")[0]
            if GLOBAL_INSTALL.search(rest):
                continue  # e.g. "npm install -g pnpm" installs a tool, not the project
            found.add(match[1])
    return found


def _is_dir(path: Path) -> bool:
    try:
        return stat.S_ISDIR(path.lstat().st_mode)
    except OSError:
        return False


def _is_file(path: Path) -> bool:
    try:
        return stat.S_ISREG(path.lstat().st_mode)
    except OSError:
        return False


def detect_package_managers(root: Path) -> tuple[PackageManagers, list[str]]:
    """Check lockfile names, README commands and GitHub Actions workflow commands."""
    warnings: list[str] = []
    lockfiles = tuple((name, tool) for name, tool in LOCKFILES if _is_file(root / name))
    readme: set[str] = set()
    for filename in READMES:
        path = root / filename
        if not _is_file(path):
            continue
        try:
            readme |= _commands(_read(path))
        except (OSError, ValueError):
            warnings.append(f"Skipped {filename}: unreadable, unsafe, oversized or invalid.")
        break  # only the first README present is used
    ci: set[str] = set()
    workflows = root.joinpath(*WORKFLOW_DIR)
    if _is_dir(root / WORKFLOW_DIR[0]) and _is_dir(workflows):
        try:
            names = sorted(
                entry.name for entry in os.scandir(workflows)
                if entry.name.lower().endswith((".yml", ".yaml"))
            )[:MAX_WORKFLOWS]
        except OSError:
            names = []
            warnings.append("Skipped CI workflows: unreadable directory.")
        skipped = False
        for name in names:
            try:
                ci |= _commands(_read(workflows / name), yaml=True)
            except (OSError, ValueError):
                skipped = True
        if skipped:
            # Workflow filenames are not echoed; they are project-controlled text.
            warnings.append("Skipped one or more CI workflow files: unreadable, unsafe, "
                            "oversized or invalid.")
    return PackageManagers(lockfiles, tuple(sorted(readme)), tuple(sorted(ci))), warnings


def detect_stack(directory: Path) -> Detection:
    """Detect declared technologies, including optional/dev dependencies."""
    if forbidden(directory.absolute()):
        raise ValueError("Excluded project directory.")
    root = directory.resolve(strict=True)
    if forbidden(root) or not root.is_dir():
        raise ValueError("Choose an existing, non-excluded project directory.")
    technologies: set[str] = set()
    warnings: list[str] = []
    for filename in MANIFESTS:
        try:
            source = _read(root / filename)
            if filename == "package.json":
                data = json.loads(source)
                if not isinstance(data, dict):
                    raise ValueError("expected object")
                technologies.add("Node.js")
                for key in ("dependencies", "devDependencies", "peerDependencies",
                            "optionalDependencies"):
                    technologies.update(
                        NODE_PACKAGES[name] for name in _mapping(data.get(key))
                        if name in NODE_PACKAGES
                    )
            else:
                if filename == "requirements.txt":
                    # A trailing backslash continues a requirement on the next line.
                    names = _names([line.rstrip().removesuffix("\\")
                                    for line in source.splitlines()])
                else:
                    names = _python_dependencies(tomllib.loads(source))
                technologies.add("Python")
                technologies.update(
                    PYTHON_PACKAGES[name] for name in names if name in PYTHON_PACKAGES
                )
        except FileNotFoundError:
            continue
        except (OSError, ValueError, RecursionError):
            # Never echo parser exceptions: they can contain source secrets.
            warnings.append(f"Skipped {filename}: unreadable, unsafe, oversized or invalid.")
    managers = PackageManagers()
    if "Node.js" in technologies:
        managers, extra = detect_package_managers(root)
        warnings.extend(extra)
    return Detection(tuple(sorted(technologies)), tuple(warnings), managers)
