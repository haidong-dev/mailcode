"""Allow `python -m mailcode` execution."""

import sys

from mailcode.cli import main

if __name__ == "__main__":
    sys.exit(main())
