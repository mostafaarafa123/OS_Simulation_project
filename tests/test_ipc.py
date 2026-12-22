"""Tests for the IPC service (Ibrahim Desouky)."""
import unittest
from multiprocessing import shared_memory
from unittest import mock

from kernel import Kernel
from kernel.syscalls import SYSCALLS
from services.ipc import IPCManager


class TestIPCManager(unittest.TestCase):
    def setUp(self):
        self.kernel = Kernel()
        self.service = IPCManager(self.kernel)
        self.kernel.register(self.service)
        self.addCleanup(self.service.stop)

    def test_every_registered_syscall_is_wired(self):
        self.assertEqual(set(self.service.calls), set(SYSCALLS["ipc"]))

    def test_unknown_call_returns_error(self):
        res = self.kernel.syscall("ipc", "no_such_call")
        self.assertFalse(res["ok"])

    # TODO (Ibrahim Desouky): add one test per system call / algorithm

    # ----- AI -----
    def send(self, message):
        res = self.kernel.syscall("ipc", "send", sender=1, receiver=2, message=message)
        self.assertTrue(res["ok"], res)
        return res["data"]["method"]

    def receive(self):
        for _ in range(20):             # a queue needs a moment to deliver
            message = self.kernel.syscall("ipc", "receive", pid=2)["data"]
            if message is not None:
                return message["content"]

    def pick(self, method):
        """From now on the model answers this method."""
        patch = mock.patch("ai.ipc_model.predict", return_value=method)
        patch.start()
        self.addCleanup(patch.stop)

    def test_ai_off_always_uses_the_queue(self):
        self.assertEqual([self.send("a"), self.send("b" * 60000)], ["queue", "queue"])

    def test_ai_picks_by_size(self):
        self.kernel.syscall("ipc", "set_ai", on=True)
        self.assertEqual(self.send("small"), "pipe")
        self.assertEqual(self.send("x" * 60000), "queue")

    def test_messages_stay_in_order_whatever_the_method(self):
        self.kernel.syscall("ipc", "set_ai", on=True)
        methods = ["shm", "pipe", "queue", "pipe", "shm", "queue"]
        for i, method in enumerate(methods):
            self.pick(method)
            self.assertEqual(self.send({"number": i}), method)
        self.kernel.syscall("ipc", "set_ai", on=False)      # switching off must not lose the old ones
        self.assertEqual([self.receive()["number"] for _ in methods], list(range(6)))
        self.assertIsNone(self.kernel.syscall("ipc", "receive", pid=2)["data"])

    def test_a_full_pipe_never_blocks(self):
        self.kernel.syscall("ipc", "set_ai", on=True)
        self.pick("pipe")
        methods = [self.send("x" * 900) for _ in range(10)]
        self.assertEqual(methods, ["pipe"] * 4 + ["queue"] * 6)
        self.assertEqual(len([self.receive() for _ in range(10)]), 10)
        self.assertEqual(self.send("x"), "pipe")            # it is empty again

    def test_stop_frees_unread_messages(self):
        self.kernel.syscall("ipc", "set_ai", on=True)
        self.pick("shm")
        self.send("never read")
        name = self.service.message_shm[2][0][0].name
        self.service.stop()
        with self.assertRaises(FileNotFoundError):
            shared_memory.SharedMemory(name=name)

    def test_ipc_works_without_a_model(self):
        self.kernel.syscall("ipc", "set_ai", on=True)
        with mock.patch("ai.ipc_model.predict", side_effect=ImportError("no sklearn")):
            self.assertEqual(self.send("a"), "queue")
        self.assertEqual(self.receive(), "a")

    def test_ai_compare_is_better(self):
        data = self.kernel.syscall("ipc", "ai_compare")["data"]
        self.assertLess(data["on"], data["off"])


if __name__ == "__main__":
    unittest.main()
