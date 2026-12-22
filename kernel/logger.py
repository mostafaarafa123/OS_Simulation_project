"""Shared logging for everyone.

Rule: no print() inside services. Use:

    from kernel.logger import get_logger
    log = get_logger("memory")
    log.info("allocated %d KB to pid %d", size, pid)

Every message is also put in log_queue; the GUI reads it with drain()
to fill its log bar.
"""
import logging
import queue

log_queue = queue.Queue()    # (level, logger name, message) for the GUI
_done = False
_console = logging.StreamHandler()     # prints the logs in the terminal


class QueueHandler(logging.Handler):
    def emit(self, record):
        log_queue.put((record.levelname, record.name, self.format(record)))


def setup(level=logging.INFO, console=True):
    """Set up the shared logger. get_logger() calls it with the default values as soon as a
    file is imported; main.py calls it again to choose the level and to turn the console off."""
    global _done
    root = logging.getLogger("os")
    root.setLevel(level)
    if not _done:
        for h in (QueueHandler(), _console):
            h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s", "%H:%M:%S"))
            root.addHandler(h)
        root.propagate = False
        _done = True
    if console:
        root.addHandler(_console)       # adding it twice does nothing
    else:
        root.removeHandler(_console)


def get_logger(name):
    """Logger for one part of the system, e.g. get_logger("scheduler")."""
    if not _done:
        setup()
    return logging.getLogger("os." + name)


def drain():
    """Take all waiting log messages out of the queue (used by the GUI)."""
    items = []
    while not log_queue.empty():
        items.append(log_queue.get())
    return items
