"""Run the File Management service on its own, without the GUI (Abdallah Hesham).

    python -m services.files.demo        (from the project root)
"""
import os
import shutil
import sys
import tempfile

# so the file also runs with VS Code's Run button, not only with python -m
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from kernel import Kernel, get_logger
from services.files import FileManager

log = get_logger("demo.files")


def main():
    # A temporary folder, so the demo never leaves files in the real sim_disk/
    demo_root = tempfile.mkdtemp()

    kernel = Kernel()
    fm = FileManager(kernel, root=demo_root)
    kernel.register(fm)
    kernel.boot()

    # short helper: call one system call of "files" and log the answer
    def files(call, **args):
        log.info("%-7s %s -> %s", call, args, kernel.syscall("files", call, **args))

    try:
        log.info("--- folders ---")
        files("mkdir", path="docs")
        files("ls", path=".")

        log.info("--- create / read / write ---")
        files("create", path="docs/a.txt", content="hello world")
        files("read", path="docs/a.txt")
        files("write", path="docs/a.txt", content="new text")                   # overwrite
        files("write", path="docs/a.txt", content=" + more", append=True)       # append
        files("read", path="docs/a.txt")
        files("info", path="docs/a.txt")
        files("ls", path="docs")

        log.info("--- rename / copy / move ---")
        files("rename", path="docs/a.txt", new_name="b.txt")
        files("copy", src="docs/b.txt", dst="c.txt")
        files("move", src="c.txt", dst="docs")          # dst is a folder -> goes inside it
        files("ls", path="docs")

        log.info("--- delete ---")
        files("delete", path="docs/b.txt")
        files("delete", path="docs/c.txt")
        files("delete", path="docs")
        files("ls", path=".")

        log.info("--- errors are answers, not crashes ---")
        files("create", path="x.txt")
        files("create", path="x.txt")                    # already exists
        files("read", path="missing.txt")                # not found
        files("delete", path=".")                        # cannot delete the root
        files("read", path="../../secret.txt")           # must be refused
        files("delete", path="x.txt")
    finally:
        kernel.shutdown()
        shutil.rmtree(demo_root, ignore_errors=True)


if __name__ == "__main__":
    main()
