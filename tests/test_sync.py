"""Tests for the Process Synchronization service (Hamza Ahmed)."""
import threading
import unittest

from kernel import Kernel
from kernel.syscalls import SYSCALLS
from services.sync import SyncManager
from services.sync.sync import SharedResource


class TestSyncManager(unittest.TestCase):
    def setUp(self):
        self.kernel = Kernel()
        self.service = SyncManager(self.kernel)
        self.kernel.register(self.service)

    def test_every_registered_syscall_is_wired(self):
        self.assertEqual(set(self.service.calls), set(SYSCALLS["sync"]))

    def test_unknown_call_returns_error(self):
        res = self.kernel.syscall("sync", "no_such_call")
        self.assertFalse(res["ok"])

    def call(self, syscall, **args):
        """Make a system call that must succeed and return its data."""
        res = self.kernel.syscall("sync", syscall, **args)
        self.assertTrue(res["ok"], res)
        return res["data"]

    def error(self, syscall, **args):
        """Make a system call that must fail and return its error."""
        res = self.kernel.syscall("sync", syscall, **args)
        self.assertFalse(res["ok"], res)
        return res["error"]

    # ----- demos -----
    def test_race_loses_updates(self):
        self.assertNotEqual(self.call("run_demo", name="race")["result"], "expected 40000, got 40000")

    def test_lock_fixes_the_race(self):
        self.assertEqual(self.call("run_demo", name="race_locked")["result"], "expected 40000, got 40000")

    def test_producer_consumer_loses_nothing(self):
        data = self.call("run_demo", name="producer_consumer")
        self.assertIn("20 produced, 20 consumed", data["result"])
        for step in data["steps"][1:]:
            in_buffer = int(step.split("(buffer ")[1].split("/")[0])
            self.assertTrue(0 <= in_buffer <= 5, step)

    def test_writer_is_always_alone(self):
        data = self.call("run_demo", name="readers_writers")
        self.assertIn("final value 2", data["result"])
        reading, writing = 0, 0
        for step in data["steps"]:
            if "reads value" in step:
                reading += 1
                self.assertEqual(writing, 0, step)
            elif "finished" in step:
                reading -= 1
            elif "starts writing" in step:
                writing += 1
                self.assertEqual((reading, writing), (0, 1), step)
            elif "wrote" in step:
                writing -= 1

    def test_deadlock_is_detected_and_ends(self):
        data = self.call("run_demo", name="deadlock")
        self.assertIn("DEADLOCK detected", data["result"])
        self.assertTrue(any("T2 got A and finished" in step for step in data["steps"]))

    def test_lock_order_prevents_deadlock(self):
        self.assertIn("2 of 2", self.call("run_demo", name="deadlock_prevented")["result"])

    def test_unknown_demo(self):
        self.assertIn("unknown demo", self.error("run_demo", name="x"))

    # ----- acquire / release / status -----
    def test_waiting_pids_get_the_lock_in_order(self):
        self.assertTrue(self.call("acquire", resource="A", pid=1)["acquired"])
        self.assertEqual(self.call("acquire", resource="A", pid=2),
                         {"resource": "A", "acquired": False, "holder": 1})
        self.call("acquire", resource="A", pid=3)
        status = self.call("status")
        self.assertEqual((status["holders"], status["waiting"]), ({"A": 1}, {"A": [2, 3]}))
        self.assertEqual(self.call("release", resource="A", pid=1)["holder"], 2)
        self.assertEqual(self.call("release", resource="A", pid=2)["holder"], 3)
        self.assertIsNone(self.call("release", resource="A", pid=3)["holder"])
        self.assertEqual(self.call("status"), {"holders": {}, "waiting": {}, "deadlock": []})

    def test_wrong_requests_fail(self):
        self.call("acquire", resource="A", pid=1)
        self.call("acquire", resource="A", pid=2)
        self.assertIn("already holds", self.error("acquire", resource="A", pid=1))
        self.assertIn("already waiting", self.error("acquire", resource="A", pid=2))
        self.assertIn("does not hold", self.error("release", resource="A", pid=2))
        self.assertIn("does not hold", self.error("release", resource="nothing", pid=1))
        self.assertIn("empty", self.error("acquire", resource="", pid=1))

    def test_circle_of_three_is_a_deadlock(self):
        for resource, pid in [("A", 1), ("B", 2), ("C", 3), ("B", 1), ("C", 2)]:
            self.assertNotIn("deadlock", self.call("acquire", resource=resource, pid=pid))
        self.assertEqual(sorted(self.call("acquire", resource="A", pid=3)["deadlock"]), [1, 2, 3])
        self.assertEqual(sorted(self.service.status()["deadlocked_pids"]), [1, 2, 3])
        self.call("release", resource="A", pid=1)
        self.assertEqual(self.call("status")["deadlock"], [])

    # ----- SharedResource (Ibrahim Desouky uses it) -----
    def test_shared_resource_protects_a_counter(self):
        res, counter = SharedResource("shm"), [0]

        def worker():
            for _ in range(2000):
                with res:
                    counter[0] += 1

        threads = [threading.Thread(target=worker) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(counter[0], 8000)
        self.assertIsNone(res.owner)

    def test_shared_resource_timeout(self):
        res = SharedResource("shm", timeout=0.05)
        self.assertTrue(res.acquire(pid=7))
        self.assertFalse(res.acquire(pid=8))
        with self.assertRaises(TimeoutError):
            with res:
                self.fail("must not enter without the lock")
        self.assertEqual(res.owner, 7)      # the failed tries did not break the owner
        res.release()
        with res:
            pass


if __name__ == "__main__":
    unittest.main()
