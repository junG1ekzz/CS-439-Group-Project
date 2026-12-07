"""Thin launcher for the Boom and Bust in the Game Industry dashboard."""

from pathlib import Path
import sys

repo_root = Path(__file__).resolve().parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from src.app import main

if __name__ == '__main__':
    main()
