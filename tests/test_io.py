"""Tests for the I/O Management service (Ali Saed)."""
import time
import unittest

from kernel import Kernel
from kernel.process import State
from kernel.syscalls import SYSCALLS
from services.io import IOManager


class TestIOManager(unittest.TestCase):
    def setUp(self):
        self.kernel = Kernel()
        self.service = IOManager(self.kernel)
        self.kernel.register(self.service)
        self.kernel.boot()
        self.p1 = self.kernel.add_process("a", burst_time=3)
        self.p2 = self.kernel.add_process("b", burst_time=3)

    def tearDown(self):
        self.kernel.shutdown()

    def wait_until(self, cond, timeout=3):
        end = time.time() + timeout
        while time.time() < end:
            if cond():
                return True
            time.sleep(0.02)
        return False

    def test_every_registered_syscall_is_wired(self):
        self.assertEqual(set(self.service.calls), set(SYSCALLS["io"]))

    def test_unknown_call_returns_error(self):
        res = self.kernel.syscall("io", "no_such_call")
        self.assertFalse(res["ok"])

    # ----- request_io -----
    def test_request_returns_immediately_and_process_waits(self):
        t = time.time()
        res = self.kernel.syscall("io", "request_io", pid=self.p1.pid, device="printer", duration=0.5)
        self.assertLess(time.time() - t, 0.2)           # did not block
        self.assertTrue(res["ok"])
        self.assertEqual(res["data"], {"pid": self.p1.pid, "device": "printer", "queued": True})
        self.assertEqual(self.kernel.get_process(self.p1.pid).state, State.WAITING)

    def test_process_back_to_ready_when_done(self):
        self.kernel.syscall("io", "request_io", pid=self.p1.pid, device="disk", duration=0.1)
        self.assertTrue(self.wait_until(lambda: self.kernel.get_process(self.p1.pid).state == State.READY))

    def test_ready_only_after_all_requests_done(self):
        pid = self.p1.pid
        self.kernel.syscall("io", "request_io", pid=pid, device="disk", duration=0.1)
        self.kernel.syscall("io", "request_io", pid=pid, device="printer", duration=0.6)
        time.sleep(0.35)       # disk is done, printer is not
        self.assertEqual(self.kernel.get_process(pid).state, State.WAITING)
        self.assertTrue(self.wait_until(lambda: self.kernel.get_process(pid).state == State.READY, 3))

    def test_unknown_device_rejected(self):
        res = self.kernel.syscall("io", "request_io", pid=1, device="toaster")
        self.assertFalse(res["ok"])
        self.assertIn("unknown device", res["error"])

    def test_bad_duration_rejected(self):
        self.assertFalse(self.kernel.syscall("io", "request_io", pid=1, device="disk", duration=0)["ok"])
        self.assertFalse(self.kernel.syscall("io", "request_io", pid=1, device="disk", duration="x")["ok"])

    def test_pid_not_in_process_table_does_not_crash(self):
        res = self.kernel.syscall("io", "request_io", pid=999, device="keyboard", duration=0.1)
        self.assertTrue(res["ok"])
        self.assertTrue(self.wait_until(
            lambda: self.kernel.syscall("io", "io_log")["data"][0]["status"] == "done"))

    # ----- device_status -----
    def test_device_status_shape_busy_and_queue(self):
        self.kernel.syscall("io", "request_io", pid=self.p1.pid, device="printer", duration=0.6)
        self.kernel.syscall("io", "request_io", pid=self.p2.pid, device="printer", duration=0.1)
        self.assertTrue(self.wait_until(
            lambda: self.kernel.syscall("io", "device_status")["data"]["printer"]["busy"]))
        st = self.kernel.syscall("io", "device_status")["data"]
        self.assertEqual(set(st), {"printer", "disk", "keyboard"})
        self.assertEqual(st["printer"]["current"], self.p1.pid)
        self.assertEqual(st["printer"]["queue"], [self.p2.pid])
        self.assertFalse(st["disk"]["busy"])
        self.assertTrue(self.wait_until(
            lambda: not self.kernel.syscall("io", "device_status")["data"]["printer"]["busy"], 4))

    # ----- io_log -----
    def test_log_records_wait_time_fifo(self):
        self.kernel.syscall("io", "request_io", pid=self.p1.pid, device="disk", duration=0.3)
        self.kernel.syscall("io", "request_io", pid=self.p2.pid, device="disk", duration=0.1)
        self.assertTrue(self.wait_until(
            lambda: all(r["status"] == "done" for r in self.kernel.syscall("io", "io_log")["data"])
            and len(self.kernel.syscall("io", "io_log")["data"]) == 2))
        log = self.kernel.syscall("io", "io_log")["data"]
        self.assertEqual([r["pid"] for r in log], [self.p1.pid, self.p2.pid])
        self.assertLess(log[0]["wait_time"], 0.2)
        self.assertGreaterEqual(log[1]["wait_time"], 0.25)       # waited for the first one
        self.assertNotIn("asked_at", log[0])

    def test_devices_work_in_parallel(self):
        self.kernel.syscall("io", "request_io", pid=self.p1.pid, device="printer", duration=0.5)
        self.kernel.syscall("io", "request_io", pid=self.p2.pid, device="disk", duration=0.5)
        time.sleep(0.2)
        st = self.kernel.syscall("io", "device_status")["data"]
        self.assertTrue(st["printer"]["busy"] and st["disk"]["busy"])

    # ----- status -----
    def test_status_has_numbers(self):
        st = self.service.status()
        for key in ("busy_devices", "queued_requests", "completed", "avg_wait_s"):
            self.assertIn(key, st)


if __name__ == "__main__":
    unittest.main()
