"""The agent_sandbox package's tests (#504), run by pytest from the checkout's root:

    python3 -m pytest -p no:cacheprovider tests/python

scripts/check.sh runs them so; scripts/coverage.sh package runs them under coverage.py.
The package is imported from the checkout, the directory above tests/, whatever the
working directory.
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
