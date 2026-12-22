"""Abdallah Hesham - File Management (simple version).

All files live inside sim_disk/. Every system call returns ok(data) or
fail("reason"). No print() here - use self.log.
"""
import shutil
import time
from functools import wraps
from pathlib import Path

from kernel.service import Service, ok, fail

# Everything lives inside this folder, never the whole machine.
DEFAULT_ROOT = Path(__file__).resolve().parents[2] / "sim_disk"


def safe(method):
    """Turn a bad path (or any file error) into fail("message") instead of a crash."""
    @wraps(method)
    def wrapper(self, *args, **kwargs):
        try:
            return method(self, *args, **kwargs)
        except PermissionError as e:
            return fail(str(e))
        except (OSError, ValueError) as e:
            return fail(f"invalid path or file error: {e}")
    return wrapper


class FileManager(Service):
    name = "files"

    def __init__(self, kernel, root=DEFAULT_ROOT):
        super().__init__(kernel)
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.calls = {
            "create": self.create, "read": self.read, "write": self.write,
            "rename": self.rename, "copy": self.copy, "move": self.move,
            "delete": self.delete, "mkdir": self.mkdir, "ls": self.ls,
            "info": self.info,
        }

    # ---------- helpers ----------
    def resolve(self, path):
        """'docs/a.txt' -> real path inside sim_disk/. Raises PermissionError if outside."""
        p = (self.root / str(path).lstrip("/\\")).resolve()
        if p != self.root and self.root not in p.parents:
            raise PermissionError(f"path {path!r} leaves the simulated disk")
        return p

    def rel(self, p):
        """real path -> 'docs/a.txt' ('.' for the root)."""
        return p.relative_to(self.root).as_posix()

    # ---------- system calls ----------
    @safe
    def create(self, path, content=""):
        p = self.resolve(path)
        if p.exists():
            return fail(f"{path} already exists")
        if not p.parent.exists():
            return fail(f"folder {self.rel(p.parent)} does not exist")
        p.write_text(content, encoding="utf-8")
        self.log.info("created %s", path)
        return ok({"path": path})

    @safe
    def read(self, path):
        p = self.resolve(path)
        if not p.is_file():
            return fail(f"no such file {path}")
        return ok(p.read_text(encoding="utf-8"))

    @safe
    def write(self, path, content, append=False):
        p = self.resolve(path)
        if not p.is_file():
            return fail(f"no such file {path} (use create first)")
        with open(p, "a" if append else "w", encoding="utf-8") as f:
            f.write(content)
        return ok({"path": path})

    @safe
    def rename(self, path, new_name):
        p = self.resolve(path)
        if p == self.root:
            return fail("cannot rename the root")
        if not p.exists():
            return fail(f"no such file or folder {path}")
        if not new_name or "/" in new_name or "\\" in new_name or new_name in (".", ".."):
            return fail(f"invalid new name {new_name!r}")
        target = p.parent / new_name
        if target.exists():
            return fail(f"{new_name} already exists")
        p.rename(target)
        return ok({"path": self.rel(target)})

    @safe
    def copy(self, src, dst):
        s, d = self.resolve(src), self.resolve(dst)
        if not s.exists():
            return fail(f"no such file or folder {src}")
        if d.is_dir():                              # dst is a folder -> put it inside
            d = d / s.name
        if d.exists():
            return fail(f"{self.rel(d)} already exists")
        if not d.parent.exists():
            return fail(f"folder {self.rel(d.parent)} does not exist")
        if s.is_dir():
            if d == s or s in d.parents:
                return fail("cannot copy a folder into itself")
            shutil.copytree(s, d)
        else:
            shutil.copy2(s, d)
        return ok({"path": self.rel(d)})

    @safe
    def move(self, src, dst):
        s, d = self.resolve(src), self.resolve(dst)
        if s == self.root:
            return fail("cannot move the root")
        if not s.exists():
            return fail(f"no such file or folder {src}")
        if d.is_dir():                              # dst is a folder -> put it inside
            d = d / s.name
        if d.exists():
            return fail(f"{self.rel(d)} already exists")
        if not d.parent.exists():
            return fail(f"folder {self.rel(d.parent)} does not exist")
        if s.is_dir() and (d == s or s in d.parents):
            return fail("cannot move a folder into itself")
        shutil.move(str(s), str(d))
        return ok({"path": self.rel(d)})

    @safe
    def delete(self, path):
        p = self.resolve(path)
        if p == self.root:
            return fail("cannot delete the root")
        if not p.exists():
            return fail(f"no such file or folder {path}")
        if p.is_dir():
            shutil.rmtree(p)
        else:
            p.unlink()
        return ok({"deleted": path})

    @safe
    def mkdir(self, path):
        p = self.resolve(path)
        if p.exists():
            return fail(f"{path} already exists")
        p.mkdir(parents=True)
        return ok({"path": path})

    @safe
    def ls(self, path="."):
        p = self.resolve(path)
        if not p.is_dir():
            return fail(f"no such folder {path}")
        entries = []
        for child in sorted(p.iterdir(), key=lambda c: (c.is_file(), c.name)):   # folders first
            entries.append({"name": child.name,
                            "type": "dir" if child.is_dir() else "file",
                            "size": child.stat().st_size if child.is_file() else 0})
        return ok(entries)

    @safe
    def info(self, path):
        p = self.resolve(path)
        if not p.exists():
            return fail(f"no such file or folder {path}")
        st = p.stat()
        fmt = lambda t: time.strftime("%Y-%m-%d %H:%M", time.localtime(t))
        return ok({"path": path, "type": "dir" if p.is_dir() else "file",
                   "size": st.st_size, "created": fmt(st.st_ctime),
                   "modified": fmt(st.st_mtime)})

    # ---------- dashboard ----------
    def status(self):
        base = super().status()                     # keeps "service"
        kinds = [p.is_dir() for p in self.root.rglob("*")]      # walk the disk only once
        base["files"] = kinds.count(False)
        base["folders"] = kinds.count(True)
        return base
