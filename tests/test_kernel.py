"""Tests for the shared kernel code (everyone depends on it - keep them green)."""
import logging
import unittest

from kernel import Kernel, Service, State, logger, ok
from kernel.syscalls import SYSCALLS
from services import ALL_SERVICES, register_all


class Echo(Service):
    name = "echo"
    has_ai = True

    def __init__(self, kernel):
        super().__init__(kernel)
        self.calls = {"say": self.say, "boom": self.boom, "plain": lambda: 42}

    def say(self, text):
        return ok(text)

    def boom(self):
        raise RuntimeError("kaboom")


class TestKernel(unittest.TestCase):
    def setUp(self):
        self.k = Kernel()
        self.k.register(Echo(self.k))

    def test_dispatch(self):
        self.assertEqual(self.k.syscall("echo", "say", text="hi"), {"ok": True, "data": "hi"})

    def test_plain_return_is_wrapped(self):
        self.assertEqual(self.k.syscall("echo", "plain"), {"ok": True, "data": 42})

    def test_unknown_service(self):
        res = self.k.syscall("nope", "x")
        self.assertFalse(res["ok"])
        self.assertIn("unknown service", res["error"])

    def test_unknown_call(self):
        self.assertFalse(self.k.syscall("echo", "nope")["ok"])

    def test_errors_never_crash(self):
        self.assertEqual(self.k.syscall("echo", "boom"), {"ok": False, "error": "kaboom"})

    def test_bad_arguments(self):
        self.assertFalse(self.k.syscall("echo", "say")["ok"])

    def test_set_ai(self):
        self.assertTrue(self.k.syscall("echo", "set_ai", on=True)["data"]["ai_enabled"])

    def test_service_without_ai_says_so(self):
        self.k.services["echo"].has_ai = False
        self.assertFalse(self.k.syscall("echo", "set_ai", on=True)["ok"])
        self.assertTrue(self.k.syscall("echo", "set_ai", on=False)["ok"])
        self.assertNotIn("ai_enabled", self.k.status()["echo"])

    def test_broken_status_does_not_stop_the_dashboard(self):
        self.k.services["echo"].status = self.k.services["echo"].boom
        self.assertEqual(self.k.status()["echo"]["error"], "kaboom")

    def test_process_table(self):
        p = self.k.add_process("a", burst_time=5)
        self.assertEqual(p.state, State.NEW)
        self.k.set_state(p.pid, State.READY)
        self.assertEqual(self.k.get_process(p.pid).state, "READY")
        self.assertEqual(self.k.add_process("b").pid, p.pid + 1)
        self.assertEqual(len(self.k.list_processes()), 2)
        with self.assertRaises(ValueError):
            self.k.set_state(p.pid, "SLEEPING")


class TestLogger(unittest.TestCase):
    def test_gui_mode_does_not_print_the_logs(self):
        root = logging.getLogger("os")
        self.addCleanup(logger.setup)           # back to the default for the other tests
        logger.setup(console=False)
        self.assertNotIn(logger._console, root.handlers)
        logger.setup(console=True)
        self.assertEqual(root.handlers.count(logger._console), 1)


class TestWiring(unittest.TestCase):
    def test_which_services_have_ai(self):
        """The AI bonus is only in the scheduler and ipc (and in the CLI)."""
        self.assertEqual([cls.name for cls in ALL_SERVICES if cls.has_ai], ["scheduler", "ipc"])
        k = register_all(Kernel())
        for cls in ALL_SERVICES:
            self.assertEqual(k.syscall(cls.name, "set_ai", on=True)["ok"], cls.has_ai, cls.name)
            self.assertEqual(k.syscall(cls.name, "ai_compare")["ok"], cls.has_ai, cls.name)

    def test_all_services_register_and_boot(self):
        k = register_all(Kernel())
        self.assertEqual(set(k.services), set(SYSCALLS))
        k.boot()
        self.assertEqual(set(k.status()), set(SYSCALLS))
        k.shutdown()

    def test_stubs_answer_with_error_not_crash(self):
        class Stub(Service):        # our own stub, so this test does not depend on a teammate
            name = "stub"

            def __init__(self, kernel):
                super().__init__(kernel)
                self.calls = {"work": self.work}

            def work(self):
                raise NotImplementedError("TODO")

        k = Kernel()
        k.register(Stub(k))
        res = k.syscall("stub", "work")
        self.assertFalse(res["ok"])
        self.assertIn("not implemented", res["error"])
        self.assertFalse(k.syscall("stub", "ai_compare")["ok"])

    def test_service_names_unique(self):
        names = [cls.name for cls in ALL_SERVICES]
        self.assertEqual(len(names), len(set(names)))


if __name__ == "__main__":
    unittest.main()
