"""Synchronization tab: run the demos, acquire / release resources, lock table."""
import tkinter as tk
from tkinter import ttk

from ui.common import SYNC_DEMOS
from ui.gui.base_tab import BaseTab
from ui.gui.widgets import Table, add_choice, add_entry, number


class SyncTab(BaseTab):
    title = "Synchronization"
    service = "sync"
    example_text = "pids 101 and 102 wait for each other: a deadlock. Release A or B to break it."
    auto_refresh = True

    def build(self):
        row = self.box("Demos")
        self.demo = add_choice(row, "demo", SYNC_DEMOS)
        self.button(row, "Run demo", self.run_demo)
        self.output = tk.Text(self.box("Demo output", expand=True), height=4, font=("Consolas", 10))
        self.output.pack(fill="both", expand=True)

        row = self.box("Shared resources")
        self.resource = add_entry(row, "resource", "printer_lock")
        self.pid = add_entry(row, "pid", 201)
        self.button(row, "Acquire", lambda: self.lock_call("acquire"))
        self.button(row, "Release", lambda: self.lock_call("release"))
        box = self.box("Locks")
        self.deadlock = tk.StringVar()
        ttk.Label(box, textvariable=self.deadlock, foreground="#B91C1C").pack(anchor="w")
        self.table = Table(box, height=3)
        self.table.pack(fill="both", expand=True)

    def refresh(self, auto=False):
        self.call("status", self.show_locks, quiet=auto)

    def show_locks(self, data):
        # data = {"holders": {"A": 1}, "waiting": {"A": [2, 3]}}
        rows = [[res, pid, data["waiting"].get(res, [])] for res, pid in data["holders"].items()]
        self.table.set_rows(["resource", "holder", "waiting"], rows)
        self.deadlock.set(f"DEADLOCK between pids {data['deadlock']}" if data.get("deadlock") else "")

    def load_example(self):
        for resource in ("A", "B"):             # still locked from the last time
            for pid in (101, 102, 101, 102):
                self.call("release", quiet=True, resource=resource, pid=pid)
        for resource, pid in (("A", 101), ("B", 102), ("B", 101), ("A", 102)):
            self.resource.set(resource)
            self.pid.set(pid)
            self.lock_call("acquire")

    def run_demo(self):
        self.output.insert("end", f"--- {self.demo.get()}\n")
        self.call("run_demo", self.show_demo, name=self.demo.get())

    def show_demo(self, data):
        for step in data["steps"]:
            self.output.insert("end", "  " + step + "\n")
        self.output.insert("end", f"result: {data['result']}\n")
        self.output.see("end")

    def lock_call(self, call):
        pid = number(self.pid, "pid")

        def show(data):
            self.output.insert("end", self.lock_text(call, pid, data) + "\n")
            self.output.see("end")
            self.refresh()
        self.call(call, show, resource=self.resource.get(), pid=pid)

    @staticmethod
    def lock_text(call, pid, data):
        """The answer of acquire / release as one line for the output box."""
        name = data["resource"]
        if call == "release":
            return f"pid {pid} released {name}, next holder: {data.get('holder') or 'nobody'}"
        if data["acquired"]:
            return f"pid {pid} got {name}"
        text = f"pid {pid} waits for {name}, held by pid {data.get('holder')}"
        return text + (f"  DEADLOCK between pids {data['deadlock']}" if data.get("deadlock") else "")
