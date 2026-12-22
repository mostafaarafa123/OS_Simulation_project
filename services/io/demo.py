"""Run the I/O Management service on its own, without the GUI (Ali Saed).

    python -m services.io.demo        (from the project root)
"""
import os
import sys
import time

# so the file also runs with VS Code's Run button, not only with python -m
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from kernel import Kernel, get_logger
from services.io import IOManager

log = get_logger("demo.io")


def main():
    kernel = Kernel()
    kernel.register(IOManager(kernel))
    kernel.boot()
    try:
        # two processes, so we can watch their states change
        a = kernel.add_process("editor", burst_time=5)
        b = kernel.add_process("browser", burst_time=3)

        log.info("bad device   -> %s", kernel.syscall("io", "request_io", pid=a.pid, device="toaster"))
        log.info("request 1    -> %s", kernel.syscall("io", "request_io", pid=a.pid, device="printer", duration=1.0))
        log.info("request 2    -> %s", kernel.syscall("io", "request_io", pid=b.pid, device="printer", duration=0.5))
        log.info("request 3    -> %s", kernel.syscall("io", "request_io", pid=b.pid, device="disk", duration=0.3))
        log.info("devices now  -> %s", kernel.syscall("io", "device_status"))
        log.info("pid %d state: %s", a.pid, kernel.get_process(a.pid).state)   # WAITING

        time.sleep(2.0)                                                       # let the workers finish
        log.info("devices later-> %s", kernel.syscall("io", "device_status"))
        log.info("pid %d state: %s", a.pid, kernel.get_process(a.pid).state)   # READY again
        log.info("io log       -> %s", kernel.syscall("io", "io_log"))
        log.info("status       -> %s", kernel.status()["io"])
    finally:
        kernel.shutdown()


if __name__ == "__main__":
    main()
