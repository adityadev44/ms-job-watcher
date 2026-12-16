"""Use the same module search path as python src/run_all.py for isolated tests."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
