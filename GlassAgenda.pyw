"""Windowless entry point for Windows (run with pythonw.exe — no console window)."""

import sys
from glass_agenda.app import main

if __name__ == "__main__":
    sys.exit(main())
