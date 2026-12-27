import sys
from pathlib import Path

# Allow running tests from a source checkout without installing the package.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
