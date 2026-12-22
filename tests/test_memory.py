"""Tests for the Memory Management service (Abdallah Ahmed)."""
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kernel import Kernel
from kernel.syscalls import SYSCALLS
from services.memory import MemoryManager


class TestMemoryManager(unittest.TestCase):
    def setUp(self):
        self.kernel = Kernel()
        self.service = MemoryManager(self.kernel)
        self.kernel.register(self.service)

    def test_every_registered_syscall_is_wired(self):
        self.assertEqual(set(self.service.calls), set(SYSCALLS["memory"]))

    def test_unknown_call_returns_error(self):
        res = self.kernel.syscall("memory", "no_such_call")
        self.assertFalse(res["ok"])

    def call(self, syscall, **args):
        res = self.kernel.syscall("memory", syscall, **args)
        self.assertTrue(res["ok"], res)
        return res["data"]

    def error(self, syscall, **args):
        res = self.kernel.syscall("memory", syscall, **args)
        self.assertFalse(res["ok"], res)
        return res["error"]

    def make_holes(self):
        """Holes of 300 KB (at 200) and 124 KB (at 900)."""
        for pid, size in [(1, 200), (2, 300), (3, 400)]:
            self.call("allocate", pid=pid, size=size)
        self.call("free", pid=2)

    def test_strategies_choose_the_right_hole(self):
        self.make_holes()
        for strategy, start in [("first", 200), ("best", 900), ("worst", 200), (None, 900)]:
            self.assertEqual(self.call("allocate", pid=4, size=100, strategy=strategy)["start"], start)
            self.call("free", pid=4)

    def test_worst_fit_differs_from_first_fit(self):
        for pid, size in [(1, 50), (2, 50), (3, 900)]:
            self.call("allocate", pid=pid, size=size)
        self.call("free", pid=1)        # holes: 50 KB at 0, 24 KB at 1000
        self.call("free", pid=3)        # now 50 KB at 0, 924 KB at 100
        self.assertEqual(self.call("allocate", pid=4, size=20, strategy="first")["start"], 0)
        self.assertEqual(self.call("allocate", pid=5, size=20, strategy="worst")["start"], 100)

    def test_free_joins_holes_on_both_sides(self):
        for pid in (1, 2, 3):
            self.call("allocate", pid=pid, size=100)
        self.call("free", pid=1)
        self.call("free", pid=3)
        self.assertEqual(self.call("memory_map"), [(0, 100, None), (100, 100, 2), (200, 824, None)])
        self.call("free", pid=2)
        self.assertEqual(self.call("memory_map"), [(0, 1024, None)])

    def test_rejection_and_fragmentation(self):
        self.make_holes()
        self.assertIn("not enough memory", self.error("allocate", pid=5, size=400))
        stats = self.call("stats")
        self.assertEqual((stats["total"], stats["used"], stats["free"]), (1024, 600, 424))
        self.assertEqual(stats["external_fragmentation"], 29.2)     # 124 of 424 KB
        self.assertEqual(self.service.status()["rejected"], 1)

    def test_whole_memory_can_be_used(self):
        self.call("allocate", pid=1, size=1024)
        self.assertEqual(self.call("stats")["external_fragmentation"], 0)
        self.assertEqual(self.call("memory_map"), [(0, 1024, 1)])

    def test_bad_input(self):
        self.assertIn("size", self.error("allocate", pid=1, size=0))
        self.assertIn("unknown strategy", self.error("allocate", pid=1, size=5, strategy="x"))
        self.assertIn("has no memory", self.error("free", pid=9))
        self.assertIn("has no memory", self.error("free", pid=None))

    def test_random_calls_keep_the_map_correct(self):
        rng = random.Random(1)
        for _ in range(2000):
            pid = rng.randint(1, 30)
            if rng.random() < 0.6:
                self.kernel.syscall("memory", "allocate", pid=pid, size=rng.randint(1, 150),
                                    strategy=rng.choice(["first", "best", "worst"]))
            else:
                self.kernel.syscall("memory", "free", pid=pid)
            end, last = 0, "start"
            for start, size, owner in self.call("memory_map"):
                self.assertEqual(start, end)                            # no gap, no overlap
                self.assertFalse(owner is None and last is None)        # no two holes in a row
                end, last = start + size, owner
            self.assertEqual(end, 1024)


if __name__ == "__main__":
    unittest.main()
