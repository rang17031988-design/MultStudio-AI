"""Frozen application entry. Do not initialize Qt before runtime validation."""

import sys
from multstudio.bootstrap import start

if __name__ == "__main__":
    sys.exit(start())
