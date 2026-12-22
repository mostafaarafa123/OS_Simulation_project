"""Parent class of every tab (Mostafa Tayel).

Each tab writes build() (make the widgets) and refresh() (load the data),
and talks to its service with self.call(...).
"""
import tkinter as tk
from tkinter import ttk

from ui.common import time_text
from ui.gui.widgets import GRAY, GREEN, RED, BarChart, add_choice
from ui.service_tests import SERVICE_TESTS, run_service_test


class BaseTab(ttk.Frame):
    title = "Tab"
    service = None          # name of the kernel service this tab uses
    ai_panel = True         # show the AI switch and the AI off/on chart on the right
    example_text = ""       # what load_example() of this tab does, shown next to its button
    auto_refresh = False    # refresh every 2 seconds while the tab is open

    def __init__(self, notebook, app):
        super().__init__(notebook, padding=8)
        self.app = app
        self.kernel = app.kernel
        if self.ai_panel:
            self.make_ai_panel()      # packed first so it keeps its space on the right
        self.body = ttk.Frame(self)
        self.body.pack(side="left", fill="both", expand=True)
        if self.service:
            self.make_test_row()
        self.build()

    def build(self):
        pass

    def refresh(self, auto=False):
        pass

    def load_example(self):
        """Do some calls with a known result, so the service can be tried with one click."""

    def make_test_row(self):
        """Load example, and the ready tests of this service (from ui/service_tests.py)."""
        box = self.box("Quick start")
        row = ttk.Frame(box)
        row.pack(fill="x")
        self.button(row, "Load example", self.load_example)
        self.ready_tests = [t for t in SERVICE_TESTS if t[0] == self.service]
        self.test_choice = add_choice(row, "   ready test", [t[1] for t in self.ready_tests], wide=True)
        self.button(row, "Run test", self.run_ready_test)
        self.button(row, "Details", self.show_test_details)
        self.button(row, "Run all", lambda: self.app.test_service(self.service))
        self.test_result = tk.StringVar(value=self.example_text)
        self.test_label = ttk.Label(box, textvariable=self.test_result, foreground=GRAY)
        self.test_label.pack(anchor="w", padx=4, pady=(3, 0))
        self.last_test = None       # (test, result) for the Details button

    def run_ready_test(self):
        """Test one thing. It runs on new copies of the services, so this tab does not change."""
        test = next(t for t in self.ready_tests if t[1] == self.test_choice.get())
        result = run_service_test(test, [type(s) for s in self.kernel.services.values()])
        self.last_test = (test, result)
        problem = next((line.strip() for line in result["steps"] if line.startswith("  FAIL")), "")
        self.test_result.set(f"{result['result']}  {test[1]}:  {result['checks']} checks, "
                             f"{time_text(result['ms'])}  {problem[4:]}")
        self.test_label.configure(foreground=GREEN if result["result"] == "PASS" else RED)
        if problem:
            self.app.error(f"{test[1]}: the test failed, press Details to see why")

    def show_test_details(self):
        if self.last_test is None:
            raise ValueError("press Run test first")
        self.app.tabs["tests"].show_one(*self.last_test)
        self.app.notebook.select(self.app.tabs["tests"])

    # ---------- helpers for the tabs ----------
    def call(self, call, on_ok=None, quiet=False, **args):
        """kernel.syscall(service, call, **args). quiet=True hides errors (used by auto refresh)."""
        return self.app.call(self.service, call, args, on_ok, quiet)

    def box(self, text, expand=False):
        """A titled frame inside the tab."""
        frame = ttk.LabelFrame(self.body, text=text, padding=6)
        frame.pack(fill="both", expand=expand, pady=3)
        return frame

    def two_columns(self):
        """Frame split in two equal halves (use grid column 0 and 1)."""
        frame = ttk.Frame(self.body)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1, uniform="half")
        frame.columnconfigure(1, weight=1, uniform="half")
        frame.rowconfigure(0, weight=1)
        return frame

    def button(self, parent, text, action):
        """A button. The line under the tabs shows its result and time. The first button of a
        row is blue. Enter in a text box presses the next button after the box."""
        def run(event=None):
            self.app.run_action(text, action)
        others = parent.winfo_children()
        first = not any(isinstance(w, ttk.Button) for w in others)
        ttk.Button(parent, text=text, command=run,
                   style="Main.TButton" if first else "TButton").pack(side="left", padx=3)
        for box in others:
            if isinstance(box, ttk.Entry) and not box.bind("<Return>"):
                box.bind("<Return>", run)

    # ---------- AI panel ----------
    def make_ai_panel(self):
        panel = ttk.LabelFrame(self, text="AI module", padding=6)
        if self.kernel.services[self.service].has_ai:       # no AI module: leave the space to the tab
            panel.pack(side="right", fill="y", padx=(8, 0))
        self.ai_on = tk.BooleanVar(value=False)
        ttk.Checkbutton(panel, text="AI on", variable=self.ai_on, command=self.toggle_ai).pack(anchor="w")
        ttk.Button(panel, text="Compare AI off vs on",
                   command=lambda: self.app.run_action("Compare AI", self.compare_ai)).pack(fill="x", pady=4)
        self.ai_chart = BarChart(panel, height=220)
        self.ai_chart.configure(width=250)
        self.ai_chart.pack(fill="both", expand=True)

    def toggle_ai(self):
        if not self.call("set_ai", on=self.ai_on.get())["ok"]:
            self.ai_on.set(False)       # the service has no AI module

    def compare_ai(self):
        # every service answers {"metric": "...", "off": number, "on": number}
        res = self.call("ai_compare", self.show_ai_compare)
        if not res["ok"]:
            self.ai_chart.message("No AI comparison yet:\n" + str(res["error"]))

    def show_ai_compare(self, data):
        self.ai_chart.draw(data["metric"], [""], [("AI off", [data["off"]], "#9AA5B1"),
                                                  ("AI on", [data["on"]], "#2E7D32")])
