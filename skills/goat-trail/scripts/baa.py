"""Zero-dependency plugin launcher for Show Me The Goat (baa) CLI."""

import os
import sys
from pathlib import Path


def _bootstrap_repo_src() -> None:
    script_dir = Path(__file__).resolve().parent
    repo_src = script_dir.parent.parent.parent / "src"
    if (repo_src / "baa" / "__init__.py").is_file():
        src_str = str(repo_src)
        src_norm = os.path.normcase(src_str)
        script_norm = os.path.normcase(str(script_dir))
        sys.path[:] = [
            entry
            for entry in sys.path
            if not entry
            or os.path.normcase(os.path.abspath(entry)) not in (src_norm, script_norm)
        ]
        sys.path.insert(0, src_str)


def main(argv: list[str] | None = None) -> int:
    """Run baa.cli.main using bundled repo src/baa/."""
    _bootstrap_repo_src()
    try:
        from baa.cli import main as cli_main
    except ImportError:
        print(
            "[ERR] Could not locate the 'baa' engine package for scripts/baa.py.",
            file=sys.stderr,
        )
        print(
            "fix: Install the full Show Me The Goat plugin repository so src/baa/ sits "
            "alongside skills/.",
            file=sys.stderr,
        )
        return 2
    return int(cli_main(argv))


if __name__ == "__main__":
    raise SystemExit(main())
