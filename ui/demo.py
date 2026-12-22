"""Run the GUI or the CLI on fake data (Phase 1), before the real services are ready.

    python -m ui.demo          # GUI with fake services
    python -m ui.demo --cli    # CLI with fake services

The real program is still `python main.py`; this only swaps the services for
ui/mock_services.py so the interface can be shown and tested end to end.
"""
import argparse
import logging
import os
import sys

# so the file also runs with VS Code's Run button, not only with python -m
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from kernel.logger import setup
from ui.mock_services import build_fake_kernel


def main(argv=None):
    parser = argparse.ArgumentParser(description="OS Simulation UI on fake data")
    parser.add_argument("--cli", action="store_true", help="start the CLI instead of the GUI")
    args = parser.parse_args(argv)
    setup(level=logging.INFO, console=args.cli)
    kernel = build_fake_kernel()
    try:
        if args.cli:
            from ui.cli import run_cli
            run_cli(kernel)
        else:
            from ui.gui import run_gui
            run_gui(kernel)
    finally:
        kernel.shutdown()


if __name__ == "__main__":
    main()
