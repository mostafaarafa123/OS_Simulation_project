"""Tests for how the services work together (one process used by several services)."""
import tempfile
import time
import unittest

from kernel import Kernel, State
from services.files import FileManager
from services.io import IOManager
from services.ipc import IPCManager
from services.memory import MemoryManager
from services.scheduler import Scheduler
from services.sync import SyncManager


class TestTogether(unittest.TestCase):
    def setUp(self):
        self.kernel = Kernel()
        for service in (Scheduler, SyncManager, MemoryManager, IOManager):
            self.kernel.register(service(self.kernel))
        self.kernel.boot()
        self.addCleanup(self.kernel.shutdown)

    def call(self, service, syscall, **args):
        res = self.kernel.syscall(service, syscall, **args)
        self.assertTrue(res["ok"], res)
        return res["data"]

    def new(self, memory=0):
        return self.call("scheduler", "create_process", name="p", burst_time=3, memory_needed=memory)["pid"]

    def state(self, pid):
        return self.kernel.get_process(pid).state

    def wait_for_state(self, pid, state, timeout=3):
        end = time.time() + timeout
        while self.state(pid) != state and time.time() < end:
            time.sleep(0.02)
        self.assertEqual(self.state(pid), state)

    def test_process_in_io_is_scheduled_after_it_comes_back(self):
        a, b = self.new(), self.new()
        self.call("io", "request_io", pid=a, device="disk", duration=0.3)
        self.call("scheduler", "compare")
        self.assertEqual([p["pid"] for p in self.call("scheduler", "run")["processes"]], [b])
        self.wait_for_state(a, State.READY)
        self.assertEqual([p["pid"] for p in self.call("scheduler", "run")["processes"]], [a])

    def test_very_short_io_never_leaves_a_process_waiting(self):
        pid = self.new()
        for _ in range(30):
            self.call("io", "request_io", pid=pid, device="disk", duration=0.0001)
        self.wait_for_state(pid, State.READY)

    def test_terminated_process_stays_terminated(self):
        pid = self.new()
        self.call("scheduler", "run")
        self.assertFalse(self.kernel.syscall("io", "request_io", pid=pid, device="disk")["ok"])
        self.assertFalse(self.kernel.syscall("sync", "acquire", resource="A", pid=pid)["ok"])
        self.assertEqual(self.state(pid), State.TERMINATED)

    def test_kill_frees_locks_io_and_memory(self):
        a, b = self.new(memory=300), self.new()
        for resource, pid in (("A", a), ("A", b), ("B", b), ("B", a)):
            self.call("sync", "acquire", resource=resource, pid=pid)
        for _ in range(3):
            self.call("io", "request_io", pid=a, device="printer", duration=0.2)
        self.call("scheduler", "kill", pid=a)
        self.assertEqual(self.call("sync", "status"), {"holders": {"A": b, "B": b}, "waiting": {}, "deadlock": []})
        self.assertNotIn(a, self.call("io", "device_status")["printer"]["queue"])
        self.assertIn("cancelled", [r["status"] for r in self.call("io", "io_log")])
        self.assertEqual(self.call("memory", "stats")["used"], 0)
        time.sleep(0.3)
        self.assertEqual(self.state(a), State.TERMINATED)

    def test_process_waits_until_it_gets_memory(self):
        big, small = self.new(memory=1000), self.new(memory=200)
        self.assertEqual((self.state(big), self.state(small)), (State.READY, State.NEW))
        self.assertEqual([p["pid"] for p in self.call("scheduler", "run")["processes"]], [big])
        self.assertEqual(self.state(small), State.READY)        # big gave its memory back
        self.assertEqual([p["pid"] for p in self.call("scheduler", "run")["processes"]], [small])
        self.assertEqual(self.call("memory", "stats")["used"], 0)


class TestIPCAndFiles(unittest.TestCase):
    def test_ipc_calls(self):
        kernel = Kernel()
        kernel.register(IPCManager(kernel))
        kernel.boot()
        self.addCleanup(kernel.shutdown)

        def call(syscall, **args):
            return kernel.syscall("ipc", syscall, **args)

        call("send", sender=1, receiver=2, message="hi")
        time.sleep(0.1)
        self.assertEqual(call("receive", pid=2)["data"], {"from": 1, "content": "hi"})
        self.assertIsNone(call("receive", pid=2)["data"])
        call("shm_write", name="b", data="first")
        call("shm_write", name="b", data="a longer text")
        self.assertEqual(call("shm_read", name="b")["data"], "a longer text")
        self.assertFalse(call("shm_read", name="missing")["ok"])
        self.assertEqual(call("pipe_send", message="ping")["data"], "child got: ping")
        self.assertEqual({e["method"] for e in call("message_log")["data"]}, {"queue", "shm", "pipe"})


if __name__ == "__main__":
    unittest.main()
