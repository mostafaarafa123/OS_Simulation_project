"""Run the Memory Management service on its own, without the GUI (Abdallah Ahmed).

    python -m services.memory.demo        (from the project root)
"""
import os
import sys

# so the file also runs with VS Code's Run button, not only with python -m
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from kernel import Kernel, get_logger
from services.memory import MemoryManager

log = get_logger("demo.memory")


def main():
    kernel = Kernel()
    kernel.register(MemoryManager(kernel))
    kernel.boot()

    # short helper: call one system call of "memory" and log the answer
    def memory(call, **args):
        log.info("%-10s %s -> %s", call, args, kernel.syscall("memory", call, **args))

    try:
        log.info("--- fill the memory, then make two holes: 300 KB and 124 KB ---")
        for pid, size in [(1, 200), (2, 300), (3, 400)]:
            memory("allocate", pid=pid, size=size)
        memory("free", pid=2)
        memory("memory_map")

        log.info("--- the same request with every strategy ---")
        for strategy in ("first", "best", "worst"):
            memory("allocate", pid=4, size=100, strategy=strategy)
            memory("free", pid=4)

        log.info("--- 424 KB are free, but no hole is big enough (external fragmentation) ---")
        memory("stats")
        memory("allocate", pid=5, size=400)

        log.info("--- free joins the holes that are next to each other ---")
        memory("free", pid=3)
        memory("memory_map")
        memory("allocate", pid=5, size=400)

        log.info("--- errors are answers, not crashes ---")
        memory("allocate", pid=6, size=0)
        memory("allocate", pid=6, size=10, strategy="random")
        memory("free", pid=99)
    finally:
        kernel.shutdown()


if __name__ == "__main__":
    main()
