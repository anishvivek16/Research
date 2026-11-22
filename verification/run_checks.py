"""Optional correctness checks, kept away from the main study's reading folder."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'qec_study'))
sys.path.insert(0, str(ROOT / 'archive'))

if __name__ == '__main__':
    suite = unittest.defaultTestLoader.discover(str(ROOT / 'verification'), pattern='test_*.py')
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(not result.wasSuccessful())
