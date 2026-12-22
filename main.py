"""Entry point: starts the kernel and the GUI (or the CLI).

    python main.py          # GUI (opens the CLI if tkinter is missing)
    python main.py --cli    # CLI console
"""
import argparse
import logging

from kernel import Kernel
from kernel.logger import get_logger, setup
from services import register_all


def build_kernel():
    kernel = Kernel()
    register_all(kernel)
    kernel.boot()
    return kernel


def main(argv=None):
    parser = argparse.ArgumentParser(description="OS Simulation")
    parser.add_argument("--cli", action="store_true", help="start the CLI instead of the GUI")
    parser.add_argument("--debug", action="store_true", help="verbose logging")
    args = parser.parse_args(argv)

    # in GUI mode the logs go to the GUI's log bar, not the console
    setup(level=logging.DEBUG if args.debug else logging.INFO, console=args.cli)
    log = get_logger("main")

    kernel = build_kernel()
    try:
        if not args.cli:
            try:
                from ui.gui import run_gui
                run_gui(kernel)
                return
            except NotImplementedError:
                log.warning("GUI not available, starting the CLI")
        from ui.cli import run_cli
        run_cli(kernel)
    finally:
        kernel.shutdown()


if __name__ == "__main__":
    main()
