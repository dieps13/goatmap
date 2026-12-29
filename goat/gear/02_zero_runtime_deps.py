"""Self-hosted check enforcing no package build layer and zero runtime dependencies."""

import ast
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_ALLOWED_ROOT_IMPORTS = frozenset(sys.stdlib_module_names | {"goatmap", "__future__"})


def check_pyproject(root: Path) -> list[str]:
    pyproject = root / "pyproject.toml"
    try:
        data = tomllib.loads(pyproject.read_text(encoding="utf-8-sig"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise RuntimeError(f"Cannot read pyproject.toml: {exc}") from exc

    errors: list[str] = []
    if "build-system" in data:
        errors.append("pyproject.toml must not define [build-system]")
    project = data.get("project")
    if isinstance(project, dict):
        deps = project.get("dependencies", [])
        if deps != []:
            errors.append("project.dependencies must remain empty")
        if "scripts" in project:
            errors.append("pyproject.toml must not define [project.scripts]")
    return errors


def _iter_python_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for rel_dir in ("src/goatmap", "skills"):
        base = root / rel_dir
        if base.is_dir():
            files.extend(sorted(base.rglob("*.py")))
    return files


def check_stdlib_imports(root: Path) -> list[str]:
    errors: list[str] = []
    for py_path in _iter_python_files(root):
        try:
            source = py_path.read_text(encoding="utf-8-sig")
            tree = ast.parse(source, filename=py_path.as_posix())
        except (OSError, SyntaxError, UnicodeDecodeError) as exc:
            raise RuntimeError(f"Cannot parse {py_path}: {exc}") from exc
        rel = py_path.relative_to(root).as_posix()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".", 1)[0]
                    if top not in _ALLOWED_ROOT_IMPORTS:
                        errors.append(
                            f"{rel}:{node.lineno}: forbidden non-stdlib import '{top}'"
                        )
            elif isinstance(node, ast.ImportFrom):
                if node.level > 0 or not node.module:
                    continue
                top = node.module.split(".", 1)[0]
                if top not in _ALLOWED_ROOT_IMPORTS:
                    errors.append(
                        f"{rel}:{node.lineno}: forbidden non-stdlib import '{top}'"
                    )
    return errors


def main() -> int:
    try:
        errors = [*check_pyproject(ROOT), *check_stdlib_imports(ROOT)]
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        return 2
    if errors:
        for line in errors:
            print(line, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
