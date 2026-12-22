"""Run the Process Synchronization service on its own, without the GUI (Hamza Ahmed).

    python -m services.sync.demo        (from the project root)
"""
import os
import sys

# so the file also runs with VS Code's Run button, not only with python -m
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from kernel import Kernel, get_logger
from services.sync import SyncManager

log = get_logger("demo.sync")


def main():
    kernel = Kernel()
    kernel.register(SyncManager(kernel))
    kernel.boot()
    try:
        def call(syscall, **args):
            log.info("%s %s -> %s", syscall, args, kernel.syscall("sync", syscall, **args))

        log.info("===== 1. the six demos =====")
        for name in ["race", "race_locked", "producer_consumer", "readers_writers",
                     "deadlock", "deadlock_prevented"]:
            call("run_demo", name=name)

        log.info("===== 2. pid 1 holds the printer, pid 2 waits and gets it after the release =====")
        call("acquire", resource="printer", pid=1)
        call("acquire", resource="printer", pid=2)
        call("status")
        call("release", resource="printer", pid=1)
        call("release", resource="printer", pid=1)      # error: pid 2 holds it now
        call("release", resource="printer", pid=2)

        log.info("===== 3. a real deadlock in the lock table =====")
        call("acquire", resource="A", pid=1)
        call("acquire", resource="B", pid=2)
        call("acquire", resource="B", pid=1)
        call("acquire", resource="A", pid=2)            # the circle closes here
        call("release", resource="A", pid=1)            # pid 1 gives up A, the circle is broken
        call("release", resource="A", pid=2)
        call("release", resource="B", pid=2)
        call("release", resource="B", pid=1)
    finally:
        kernel.shutdown()


if __name__ == "__main__":
    main()
