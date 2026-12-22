"""Run the IPC service on its own, without the GUI (Ibrahim Desouky).

    python -m services.ipc.demo        (from the project root)
"""
import os
import sys

# so the file also runs with VS Code's Run button, not only with python -m
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from kernel import Kernel, get_logger
from services.ipc import IPCManager

log = get_logger("demo.ipc")


def main():
    kernel = Kernel()
    kernel.register(IPCManager(kernel))
    kernel.boot()
    try:
        # message passing: two messages to process 2, then read until the mailbox is empty
        log.info("%s", kernel.syscall("ipc", "send", sender=1, receiver=2, message="hello"))
        log.info("%s", kernel.syscall("ipc", "send", sender=1, receiver=2, message="second message"))
        log.info("%s", kernel.syscall("ipc", "receive", pid=2))
        log.info("%s", kernel.syscall("ipc", "receive", pid=2))
        log.info("%s", kernel.syscall("ipc", "receive", pid=2))    # empty -> ok(None)

        # shared memory
        log.info("%s", kernel.syscall("ipc", "shm_write", name="buf", data="some text"))
        log.info("%s", kernel.syscall("ipc", "shm_read", name="buf"))
        log.info("%s", kernel.syscall("ipc", "shm_read", name="missing"))    # fail

        # pipe to the child process
        log.info("%s", kernel.syscall("ipc", "pipe_send", message="ping"))

        # the log the GUI shows
        log.info("%s", kernel.syscall("ipc", "message_log"))

        # with the AI on, a decision tree picks the method. The answer says which one.
        kernel.syscall("ipc", "set_ai", on=True)
        log.info("%s", kernel.syscall("ipc", "send", sender=1, receiver=2, message="small"))
        log.info("%s", kernel.syscall("ipc", "send", sender=1, receiver=2, message="big " * 25000))
        log.info("%s", kernel.syscall("ipc", "receive", pid=2))
        log.info("%s bytes", len(kernel.syscall("ipc", "receive", pid=2)["data"]["content"]))
        log.info("%s", kernel.syscall("ipc", "ai_compare"))
    finally:
        kernel.shutdown()


if __name__ == "__main__":
    main()
