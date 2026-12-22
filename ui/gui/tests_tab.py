"""Service tests tab: run the checks of ui/service_tests.py and show PASS / FAIL."""
import tkinter as tk
from tkinter import ttk

from ui.common import time_text
from ui.gui.base_tab import BaseTab
from ui.gui.widgets import GRAY, GREEN, RED, Table, add_choice
from ui.service_tests import SERVICE_TESTS, run_service_test

COLUMNS = ["no", "service", "test", "result", "checks", "time"]


class TestsTab(BaseTab):
    title = "Service tests"
    ai_panel = False

    def build(self):
        row = self.box("Run tests (on new copies of the services, your data does not change)")
        self.choice = add_choice(row, "service", ["all"] + list(self.kernel.services))
        self.button(row, "Run tests", self.run)
        self.summary = tk.StringVar(value="not run yet")
        self.summary_label = ttk.Label(row, textvariable=self.summary, font=("Segoe UI", 11, "bold"))
        self.summary_label.pack(side="left", padx=12)

        self.table = Table(self.box("Results (click a test to see its steps)", expand=True), height=6,
                           row_color=lambda row: {"PASS": GREEN, "FAIL": RED}.get(row[3], GRAY))
        self.table.pack(fill="both", expand=True)
        self.table.tree.bind("<<TreeviewSelect>>", lambda e: self.show_steps())
        self.steps = tk.Text(self.box("Steps: every system call and its answer", expand=True), height=7,
                             font=("Consolas", 9), wrap="word", state="disabled")
        self.steps.pack(fill="both", expand=True)
        self.steps.tag_configure("PASS", foreground=GREEN)
        self.steps.tag_configure("FAIL", foreground=RED)

        self.tests, self.results = [], []
        self.running = False

    def run(self, service=None):
        """Run the tests of one service, or of all of them."""
        if self.running:
            raise ValueError("the tests are still running")
        if service:
            self.choice.set(service)
        wanted = self.choice.get()
        self.tests = [t for t in SERVICE_TESTS
                      if t[0] in self.kernel.services and wanted in ("all", t[0])]
        self.results = []
        self.running = True
        self.show_results()
        self.after(20, self.run_next)

    def show_one(self, test, result):
        """Show a test that was run in the tab of its service."""
        if self.running:
            raise ValueError("the tests are still running")
        self.tests, self.results = [test], [result]
        self.show_results()
        self.table.select(0)
        self.show_steps()

    def run_next(self):
        """One test at a time, so the window can redraw between two tests."""
        classes = [type(s) for s in self.kernel.services.values()]
        self.results.append(run_service_test(self.tests[len(self.results)], classes))
        self.running = len(self.results) < len(self.tests)
        self.show_results()
        if self.running:
            self.after(20, self.run_next)
        else:       # open the first test that failed, else the first one
            failed = [i for i, r in enumerate(self.results) if r["result"] == "FAIL"]
            self.table.select(failed[0] if failed else 0)

    def show_results(self):
        rows = [[i + 1, r["service"], r["test"], r["result"], r["checks"], time_text(r["ms"])]
                for i, r in enumerate(self.results)]
        rows += [[i + 1, t[0], t[1], "...", "", ""]
                 for i, t in enumerate(self.tests) if i >= len(self.results)]
        self.table.set_rows(COLUMNS, rows)
        self.table.tree.column("no", width=40, stretch=False)
        self.table.tree.column("test", width=480)
        failed = sum(1 for r in self.results if r["result"] == "FAIL")
        total = time_text(sum(r["ms"] for r in self.results))
        text = f"{len(self.results) - failed} passed, {failed} failed, total time {total}"
        self.summary.set(text + (f"  (running {len(self.results) + 1} of {len(self.tests)})" if self.running else ""))
        self.summary_label.configure(foreground=RED if failed else GRAY if self.running else GREEN)

    def show_steps(self):
        row = self.table.selected_row()
        if not row or int(row[0]) > len(self.results):
            return
        self.steps.configure(state="normal")
        self.steps.delete("1.0", "end")
        for line in self.results[int(row[0]) - 1]["steps"]:
            self.steps.insert("end", line + "\n", line.split()[0])      # the tag colors PASS / FAIL
        self.steps.see("end")       # the last steps are the checks
        self.steps.configure(state="disabled")
