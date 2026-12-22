"""Tests for the CLI, the GUI and the CLI AI (Mostafa Tayel).

Most tests use the fake services (ui/mock_services.py). One test runs every
command on the real services: unfinished ones must give an error, never a crash.
The GUI tests are skipped if tkinter or a screen is not available.
"""
import gc
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from kernel import Kernel
from services import ALL_SERVICES, register_all
from ui.cli import OSShell, gantt_text, memory_text
from ui.common import parse_args, text_table, time_text, to_table
from ui.mock_services import FakeScheduler, build_fake_kernel
from ui.service_tests import SERVICE_TESTS, run_service_test


def real_kernel(test):
    """The real services, with the files in a temporary folder and not in sim_disk/."""
    kernel = register_all(Kernel())
    folder = tempfile.TemporaryDirectory()
    test.addCleanup(folder.cleanup)
    kernel.services["files"].root = Path(folder.name).resolve()
    return kernel


def make_shell(kernel, ai=False):
    output = io.StringIO()
    return OSShell(kernel, ai=ai, stdout=output), output


def run(shell, output, *lines):
    """Run some commands and return what they printed."""
    start = len(output.getvalue())
    for line in lines:
        shell.onecmd(line)
    return output.getvalue()[start:]


class TestCLI(unittest.TestCase):
    def setUp(self):
        self.kernel = build_fake_kernel()
        self.shell, self.output = make_shell(self.kernel)

    def test_parse_args(self):
        self.assertEqual(parse_args(["pid=3", "size=2.5", "on=true", "name=x"]),
                         {"pid": 3, "size": 2.5, "on": True, "name": "x"})

    def test_sys_command_goes_through_kernel(self):
        shell, output = make_shell(real_kernel(self))
        text = run(shell, output, "sys scheduler set_ai on=true", "sys nope x")
        self.assertIn("OK:", text)
        self.assertIn("unknown service", text)

    def test_processes(self):
        text = run(self.shell, self.output, "new editor 5 2", "new game 3", "ps")
        self.assertIn("editor", text)
        self.assertIn("game", text)
        text = run(self.shell, self.output, "run RR 2")
        self.assertIn("RR gantt chart", text)
        self.assertIn("avg_waiting", text)
        self.assertIn("SRTF", run(self.shell, self.output, "compare"))
        self.assertIn("killed process 2", run(self.shell, self.output, "kill 2"))

    def test_memory(self):
        text = run(self.shell, self.output, "alloc 1 200", "alloc 2 100 best", "mem", "free 1", "memstats")
        self.assertIn("allocated 200 KB to pid 1", text)
        self.assertIn("freed memory of pid 1", text)
        self.assertIn("used", text)
        self.assertIn("ERROR", run(self.shell, self.output, "alloc 1 99999"))

    def test_files(self):
        text = run(self.shell, self.output, "mkdir work", "touch work/a.txt hello world", "ls work",
                   "cat work/a.txt", "append work/a.txt !", "cat work/a.txt", "rename work/a.txt b.txt",
                   "cp work/b.txt c.txt", "mv c.txt docs", "info work/b.txt", "rm work/b.txt", "ls work")
        self.assertIn("hello world!", text)
        self.assertIn("renamed", text)
        self.assertIn("(empty folder)", text)
        self.assertIn("ERROR", run(self.shell, self.output, "cat nope.txt"))

    def test_ipc(self):
        text = run(self.shell, self.output, 'send 1 2 "hi there"', "recv 2", "recv 2", "msgs",
                   "shm write seg 42", "shm read seg", "pipe ping")
        self.assertIn("from 1: hi there", text)
        self.assertIn("(no messages)", text)
        self.assertIn("child got: ping", text)

    def test_io_and_sync(self):
        text = run(self.shell, self.output, "io 1 printer 2", "devices", "iolog", "demo deadlock",
                   "lock A 1", "lock A 2", "locks", "unlock A 1")
        self.assertIn("printer", text)
        self.assertIn("DEADLOCK", text)
        self.assertIn("holders", text)

    def test_ai_switches(self):
        text = run(self.shell, self.output, "ai scheduler on", "aicompare scheduler", "ai memory on", "aicompare memory")
        self.assertIn("scheduler AI on", text)
        self.assertTrue(self.kernel.services["scheduler"].ai_enabled)
        self.assertIn("AI off = 6.5", text)
        self.assertEqual(text.count("ERROR: memory has no AI module"), 2)

    def test_bad_input_never_crashes(self):
        text = run(self.shell, self.output, "kill", "kill abc", "run NOPE", 'send 1 2 "unclosed',
                   "help", "help alloc", "status", "ai scheduler maybe")
        self.assertIn("usage: kill <pid>", text)
        self.assertIn("unknown algorithm", text)

    def test_did_you_mean(self):
        self.assertIn("Did you mean: alloc", run(self.shell, self.output, "aloc 1 2"))

    def test_real_services_never_crash(self):
        shell, output = make_shell(real_kernel(self))
        for line in ["ps", "new a 3", "run", "compare", "kill 1", "mem", "memstats", "alloc 1 10", "free 1",
                     "ls", "cat a", "mkdir d", "touch f", "send 1 2 hi", "recv 2", "msgs", "shm read s",
                     "pipe x", "io 1 disk", "devices", "iolog", "demo race", "lock r 1", "locks", "status"]:
            shell.onecmd(line)
        self.assertIn("ERROR: no such file a", output.getvalue())


class TestServiceTests(unittest.TestCase):
    """The checks behind the "Service tests" tab of the GUI."""

    def test_real_services_pass(self):
        for test in SERVICE_TESTS:
            with self.subTest(service=test[0], test=test[1]):
                result = run_service_test(test, ALL_SERVICES)
                self.assertEqual(result["result"], "PASS", "\n".join(result["steps"]))

    def test_a_wrong_service_fails(self):
        """The fake scheduler is first come, first served whatever you ask for: the SJF test must notice it."""
        test = next(t for t in SERVICE_TESTS if t[1].startswith("SJF"))
        result = run_service_test(test, [FakeScheduler])
        self.assertEqual(result["result"], "FAIL")
        self.assertIn("expected 7.75, got 8.75", "\n".join(result["steps"]))

    def test_a_crash_is_a_fail(self):
        def crash(t):
            raise KeyError("oops")
        result = run_service_test(("memory", "crash", crash, False), ALL_SERVICES)
        self.assertEqual((result["result"], result["checks"]), ("FAIL", "0/1"))


class TestHelpers(unittest.TestCase):
    def test_time_text(self):
        self.assertEqual([time_text(0.123), time_text(1500)], ["0.12 ms", "1.50 s"])

    def test_tables(self):
        columns, rows = to_table([{"a": 1}, {"a": 2, "b": 3}])
        self.assertEqual(columns, ["a", "b"])
        self.assertIn("a", text_table(columns, rows))

    def test_gantt_and_memory_text(self):
        self.assertIn("| P1 | P2 |", gantt_text([(1, 0, 3), (2, 3, 5)]))
        self.assertIn("free", memory_text([(0, 100, 1), (100, 50, None)]))


class TestCLIModel(unittest.TestCase):
    def test_plain_english(self):
        from ai.cli_model import guess
        for text, command in [("show me all the processes", "ps"), ("kil 3", "kill 3"),
                              ("allocate 300 kb for process 2", "alloc 2 300"),
                              ("create a folder docs", "mkdir docs"), ("move notes.txt to docs", "mv notes.txt docs")]:
            self.assertEqual(guess(text)[0], command)

    def test_ai_is_better_than_no_ai(self):
        from ai.cli_model import compare
        result = compare()
        self.assertGreater(result["on"], result["off"])

    def test_test_rows_are_not_in_training(self):
        from ai.cli_model import load_data
        rows = load_data()
        train = {r["text"] for r in rows if r["split"] == "train"}
        test = {r["text"] for r in rows if r["split"] == "test"}
        self.assertFalse(train & test)

    def test_shell_uses_ai(self):
        shell, output = make_shell(build_fake_kernel(), ai=True)
        self.assertIn("AI: understood as `mem`", run(shell, output, "show me the memory map"))

    def test_sentences_that_start_with_a_command(self):
        shell, output = make_shell(build_fake_kernel(), ai=True)
        text = run(shell, output, "new a 3", "run round robin with quantum 3")
        self.assertIn("understood as `run RR 3`", text)
        self.assertIn("ERROR: unknown algorithm NOPE", run(shell, output, "run NOPE"))

    def test_a_removed_algorithm_is_refused(self):
        """Asking for FCFS or priority must not quietly run another algorithm."""
        shell, output = make_shell(build_fake_kernel(), ai=True)
        text = run(shell, output, "new a 3", "run fcfs", "start scheduling with fcfs")
        self.assertEqual(text.count("ERROR: unknown algorithm FCFS"), 2)
        self.assertNotIn("gantt chart", text)

    def test_algorithm_names_match_the_scheduler(self):
        from services.scheduler.scheduler import ALGORITHMS as real
        from ui.common import ALGORITHMS as shown
        self.assertEqual(set(shown), set(real))


def screen_available():
    try:
        import tkinter
        tkinter.Tk().destroy()
        return True
    except Exception:
        return False


@unittest.skipUnless(screen_available(), "no tkinter / screen")
class TestGUI(unittest.TestCase):
    def setUp(self):
        from ui.gui.app import OSApp
        self.kernel = build_fake_kernel()
        self.app = OSApp(self.kernel)
        self.addCleanup(gc.collect)      # after close: free tkinter's variables in the main thread
        self.addCleanup(self.app.close)

    def test_tabs(self):
        titles = [self.app.notebook.tab(t, "text") for t in self.app.notebook.tabs()]
        self.assertEqual(titles, ["Dashboard", "CPU Scheduling", "Synchronization", "IPC", "Memory",
                                  "Files", "I/O", "Service tests", "Timing"])

    def test_buttons(self):
        tabs = self.app.tabs
        tabs["scheduler"].create()
        tabs["scheduler"].add_random()
        self.assertEqual(len(self.kernel.processes), 6)
        tabs["scheduler"].run()
        self.assertGreater(tabs["scheduler"].results.count(), 0)
        tabs["memory"].allocate()
        self.assertEqual(tabs["memory"].table.count(), 2)
        tabs["files"].new_file("x.txt", "hello")
        self.assertEqual(tabs["files"].editor.get("1.0", "end-1c"), "hello")
        tabs["ipc"].send()
        self.assertEqual(tabs["ipc"].table.count(), 1)
        tabs["io"].request()
        self.assertEqual(tabs["io"].log_table.count(), 1)
        tabs["sync"].lock_call("acquire")
        self.assertEqual(tabs["sync"].table.count(), 1)
        tabs["ipc"].ai_on.set(True)
        tabs["ipc"].toggle_ai()
        self.assertTrue(self.kernel.services["ipc"].ai_enabled)
        tabs["dashboard"].refresh()
        self.assertEqual(tabs["dashboard"].services.count(), 6)

    def test_auto_refresh_keeps_the_selected_row(self):
        tab = self.app.tabs["scheduler"]
        tab.add_random()
        tree = tab.table.tree
        tree.selection_set(tree.get_children()[1])
        self.kernel.syscall("scheduler", "kill", pid=1)     # the table changes
        tab.refresh(auto=True)
        self.assertEqual(tab.table.selected_row()[0], "2")
        tab.kill_selected()
        self.assertEqual(self.kernel.get_process(2).state, "TERMINATED")

    def test_memory_auto_lets_the_service_choose(self):
        sent = []
        self.kernel.services["memory"].calls["allocate"] = lambda **args: sent.append(args)
        tab = self.app.tabs["memory"]
        tab.allocate()
        tab.strategy.set("best")
        tab.allocate()
        self.assertEqual([args["strategy"] for args in sent], [None, "best"])

    def test_log_bar_does_not_grow_forever(self):
        from ui.gui.app import LOG_LINES
        self.app.write_log([("INFO", str(i)) for i in range(LOG_LINES)])
        self.app.write_log([("INFO", "newest")] * 10)
        lines = self.app.log.get("1.0", "end-1c").splitlines()
        self.assertEqual((len(lines), lines[0], lines[-1]), (LOG_LINES, "10", "newest"))


@unittest.skipUnless(screen_available(), "no tkinter / screen")
class TestGUIRealServices(unittest.TestCase):
    def test_errors_go_to_log_bar(self):
        from ui.gui.app import OSApp
        app = OSApp(real_kernel(self))
        self.addCleanup(gc.collect)      # after close: free tkinter's variables in the main thread
        self.addCleanup(app.close)
        app.tabs["files"].open_file("missing.txt")
        self.assertIn("no such file", app.last_error.get())

    def test_ai_panels(self):
        """Only the scheduler and ipc have an AI panel, and their switch really changes the work."""
        from ui.gui.app import OSApp
        app = OSApp(real_kernel(self))
        self.addCleanup(gc.collect)      # after close: free tkinter's variables in the main thread
        self.addCleanup(app.close)
        self.assertEqual([name for name in app.kernel.services if app.tabs[name].ai_chart.master.winfo_manager()],
                         ["scheduler", "ipc"])
        for name in ("scheduler", "ipc"):
            app.tabs[name].ai_on.set(True)
            app.tabs[name].toggle_ai()
        tab = app.tabs["scheduler"]
        tab.load_example()
        tab.run()
        self.assertEqual(tab.results.shown[0][-1], "AI burst")
        app.tabs["ipc"].send()
        self.assertEqual(self.last_method(app), "pipe")
        app.tabs["memory"].ai_on.set(True)
        app.tabs["memory"].toggle_ai()
        self.assertFalse(app.tabs["memory"].ai_on.get())    # no AI module: it switches back
        app.tabs["dashboard"].refresh()
        self.assertEqual([row[1] for row in app.tabs["dashboard"].services.shown[1]], ["on", "-", "on", "-", "-", "-"])

    @staticmethod
    def last_method(app):
        return app.kernel.syscall("ipc", "message_log")["data"][-1]["method"]

    def test_every_example_works(self):
        from ui.gui.app import OSApp
        kernel = real_kernel(self)
        kernel.boot()
        self.addCleanup(kernel.shutdown)
        app = OSApp(kernel)
        self.addCleanup(gc.collect)      # after close: free tkinter's variables in the main thread
        self.addCleanup(app.close)
        for name in kernel.services:
            for _ in range(2):          # a second click must work too
                app.tabs[name].load_example()
            self.assertEqual(app.last_error.get(), "", name)
        self.assertEqual([b[1] for b in kernel.services["memory"].blocks if b[2] is None], [300, 120, 504])
        self.assertIn("DEADLOCK", app.tabs["sync"].deadlock.get())
        self.assertEqual(app.tabs["scheduler"].results.count(), 3)
        self.assertEqual(app.tabs["files"].table.count(), 2)

    def test_ready_test_in_the_tab(self):
        from ui.gui.app import OSApp
        app = OSApp(real_kernel(self))
        self.addCleanup(gc.collect)
        self.addCleanup(app.close)
        tab = app.tabs["scheduler"]
        self.assertRaises(ValueError, tab.show_test_details)        # nothing was run yet
        tab.test_choice.set("SJF: average times")
        tab.run_ready_test()
        self.assertIn("PASS  SJF: average times:  2/2 checks", tab.test_result.get())
        self.assertIn(" ms", tab.test_result.get())
        self.assertEqual(len(app.kernel.processes), 0)
        tab.show_test_details()
        self.assertEqual(app.tabs["tests"].table.count(), 1)
        self.assertIn("PASS  avg waiting: 7.75", app.tabs["tests"].steps.get("1.0", "end"))

    def test_press_every_button(self):
        """Press every button of every tab with every choice of its drop-down lists.
        Refused input is fine, an exception is not."""
        from tkinter import ttk
        from ui.gui.app import OSApp
        kernel = real_kernel(self)
        kernel.boot()
        self.addCleanup(kernel.shutdown)
        app = OSApp(kernel)
        self.addCleanup(gc.collect)
        self.addCleanup(app.close)
        crashes, messages = [], []
        app.root.report_callback_exception = lambda *error: crashes.append(error)

        def widgets(parent, kind):
            for w in parent.winfo_children():
                if isinstance(w, kind):
                    yield w
                yield from widgets(w, kind)

        with mock.patch("ui.gui.files_tab.simpledialog.askstring", side_effect=lambda *a, **k: k["initialvalue"] or "new"), \
                mock.patch("ui.gui.files_tab.messagebox.askyesno", return_value=True):
            for name, tab in app.tabs.items():
                app.notebook.select(tab)
                app.root.update()
                for button in list(widgets(tab, ttk.Button)):
                    lists = [w for w in button.master.winfo_children() if isinstance(w, ttk.Combobox)]
                    text = button["text"]
                    # the ready tests have their own test, so one of them is enough here
                    choices = lists[0]["values"] if lists and text != "Run tests" else [None]
                    if text in ("Load example", "Run test", "Details", "Run all"):
                        choices = choices[:1]
                    for choice in choices:
                        if choice:
                            lists[0].set(choice)
                        if text in ("Run", "Compare all algorithms"):       # they need READY processes
                            tab.load_example()
                        if text == "Kill selected":
                            tab.table.select(0)
                        if name == "files":         # Rename, Copy, Move and Delete need a selected row
                            tab.refresh()
                            if tab.table.count():
                                tab.table.select(tab.table.count() - 1)
                        button.invoke()
                        app.root.update()
                        while app.tabs["tests"].running:
                            app.root.update()
                        app.notebook.select(tab)
                        messages.append(f"{name:10} {text:22} {choice or '':20} {app.message.get()}")
        self.assertEqual(crashes, [], "\n".join(messages))
        self.assertGreater(len(messages), 50)
        # what must work in this order; the rest may be refused (the name exists already, ...)
        for text in ("Load example", "Run ", "Run test", "Run all", "Compare all", "Same processes", "Kill", "Allocate",
                     "Send", "Receive", "Write", "Read", "Request", "New file", "Copy", "Delete", "Save"):
            bad = [m for m in messages if m[11:].startswith(text) and "\u2717" in m]
            self.assertEqual(bad, [])
        if os.environ.get("SHOW_MESSAGES"):         # to read what every button answered
            print("\n".join(messages))

    def test_time_and_result_of_a_button(self):
        from ui.gui.app import OSApp
        app = OSApp(real_kernel(self))
        self.addCleanup(gc.collect)
        self.addCleanup(app.close)
        tab = app.tabs["memory"]
        app.run_action("Allocate", tab.allocate)
        self.assertRegex(app.message.get(), r"Allocate: done in \d+\.\d\d ms")
        tab.size.set("9999")
        app.run_action("Allocate", tab.allocate)
        self.assertIn("not enough memory", app.message.get())
        tab.size.set("abc")
        app.run_action("Allocate", tab.allocate)
        self.assertIn("size must be a number", app.message.get())
        self.assertEqual(app.timings["memory", "allocate"]["times"], 2)     # the last one never called it
        app.tabs["timing"].refresh()
        self.assertIn("allocate", [row[1] for row in app.tabs["timing"].table.shown[1]])
        app.tabs["timing"].clear()
        self.assertEqual(app.tabs["timing"].table.count(), 0)

    def test_tests_tab(self):
        from ui.gui.app import OSApp
        kernel = real_kernel(self)
        app = OSApp(kernel)
        self.addCleanup(gc.collect)      # after close: free tkinter's variables in the main thread
        self.addCleanup(app.close)
        tab = app.tabs["tests"]
        app.test_service("memory")
        self.assertRaises(ValueError, tab.run)      # a second click while it is running
        while tab.running:
            app.root.update()
        app.root.update()
        self.assertEqual(app.current_tab(), tab)
        self.assertIn("4 passed, 0 failed, total time", tab.summary.get())
        self.assertIn("memory.allocate", tab.steps.get("1.0", "end"))
        self.assertEqual(kernel.services["memory"].numbers()["used"], 0)     # our services did not change


if __name__ == "__main__":
    unittest.main()
