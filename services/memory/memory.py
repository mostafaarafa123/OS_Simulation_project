"""Abdallah Ahmed - Memory Management.

Memory is one list of blocks (start, size, pid) in address order. pid None = a free hole.
Two holes are never next to each other, because free() joins them. So every call needs
only one short walk over the list.

Strategies (allocate(strategy=...)):
  first   the first hole that is big enough
  best    the smallest hole that is big enough (the default: in our random tests it
          rejected slightly fewer requests than the other two in most cases)
  worst   the biggest hole

System calls are registered in kernel/syscalls.py under "memory".
Rule: no print() here - use self.log (the shared logger).
"""
import threading

from kernel.service import Service, ok, fail

STRATEGIES = ("first", "best", "worst")


class MemoryManager(Service):
    name = "memory"

    def __init__(self, kernel, size=1024):
        super().__init__(kernel)
        self.size = size                    # KB
        self.strategy = "best"              # used when allocate() gets no strategy
        self.blocks = [(0, size, None)]     # (start, size, pid); pid None = hole
        self.rejected = 0
        self.lock = threading.RLock()       # protects blocks
        self.calls = {
            "allocate": self.allocate,
            "free": self.free,
            "memory_map": self.memory_map,
            "stats": self.stats,
        }

    def status(self):
        """The dashboard shows this dict."""
        base = super().status()
        numbers = self.numbers()
        base["used_kb"] = numbers["used"]
        base["free_kb"] = numbers["free"]
        base["rejected"] = self.rejected
        return base

    def process_ended(self, pid):
        """A process finished or was killed: free what it still has."""
        with self.lock:
            if any(owner == pid for _, _, owner in self.blocks):
                self.free(pid)

    # ----- helpers -----
    def find_hole(self, size, strategy):
        """Index in self.blocks of the hole to use, or None if no hole is big enough."""
        chosen = None
        for i, (_, hole, pid) in enumerate(self.blocks):
            if pid is not None or hole < size:
                continue
            if strategy == "first" or hole == size and strategy == "best":
                return i                    # cannot get better, stop here
            if (chosen is None
                    or strategy == "best" and hole < self.blocks[chosen][1]
                    or strategy == "worst" and hole > self.blocks[chosen][1]):
                chosen = i
        return chosen

    def numbers(self):
        """used, free, biggest hole and external fragmentation, in one walk."""
        with self.lock:
            holes = [size for _, size, pid in self.blocks if pid is None]
        free, biggest = sum(holes), max(holes, default=0)
        # part of the free memory that is outside the biggest hole
        fragmentation = round(100 * (1 - biggest / free), 1) if free else 0
        return {"total": self.size, "used": self.size - free, "free": free,
                "biggest_hole": biggest, "external_fragmentation": fragmentation}

    # ----- system calls -----
    def allocate(self, pid, size, strategy=None):
        size = int(size)
        strategy = strategy or self.strategy
        if size <= 0:
            return fail("size must be > 0")
        if strategy not in STRATEGIES:
            return fail(f"unknown strategy {strategy}, choose one of {', '.join(STRATEGIES)}")
        if pid is None:
            return fail("pid is required")
        if self.kernel.is_terminated(pid):
            return fail(f"pid {pid} is terminated")
        with self.lock:
            i = self.find_hole(size, strategy)
            if i is None:
                self.rejected += 1
                n = self.numbers()
                return fail(f"not enough memory for {size} KB "
                            f"(free {n['free']} KB, biggest hole {n['biggest_hole']} KB)")
            start, hole, _ = self.blocks[i]
            new = [(start, size, pid)]
            if hole > size:
                new.append((start + size, hole - size, None))   # the rest stays a hole
            self.blocks[i:i + 1] = new
        self.log.info("%s fit: pid %s got %d KB at %d", strategy, pid, size, start)
        return ok({"pid": pid, "start": start, "size": size, "strategy": strategy})

    def free(self, pid):
        """Free every block of pid and join the holes that are next to each other."""
        with self.lock:
            freed, blocks = 0, []
            for start, size, owner in self.blocks:
                if owner == pid and pid is not None:
                    owner = None
                    freed += size
                if owner is None and blocks and blocks[-1][2] is None:
                    blocks[-1] = (blocks[-1][0], blocks[-1][1] + size, None)
                else:
                    blocks.append((start, size, owner))
            if not freed:
                return fail(f"pid {pid} has no memory")
            self.blocks = blocks
        self.log.info("pid %s freed %d KB", pid, freed)
        return ok({"pid": pid, "freed": freed})

    def memory_map(self):
        with self.lock:
            return ok(list(self.blocks))

    def stats(self):
        return ok(self.numbers())
