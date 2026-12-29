"""Zero-dependency plugin launcher for Show Me The Goat (baa) CLI."""

import sys
from pathlib import Path


def _bootstrap_repo_src() -> None:
    repo_src = Path(__file__).resolve().parents[3] / "src"
    if (repo_src / "goatmap" / "__init__.py").is_file():
        src_str = str(repo_src)
        if src_str not in sys.path:
            sys.path.insert(0, src_str)


def main(argv: list[str] | None = None) -> int:
    """Run goatmap.cli.main using bundled repo src/ or an installed goatmap package."""
    _bootstrap_repo_src()
    try:
        from goatmap.cli import main as cli_main
    except ImportError:
        print(
            "[ERR] Could not locate the 'goatmap' package for scripts/baa.py.",
            file=sys.stderr,
        )
        print(
            "fix: Install the full Show Me The Goat plugin repository so src/goatmap/ sits "
            "alongside skills/.",
            file=sys.stderr,
        )
        return 2
    return int(cli_main(argv))


if __name__ == "__main__":
    raise SystemExit(main())
