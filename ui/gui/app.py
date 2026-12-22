"""Mostafa Tayel - the GUI main window.

    python main.py        (real services)
    python -m ui.demo     (fake data)

One tab per service, plus a Dashboard and a tab that tests the services. Every button calls kernel.syscall(...).
The line under the tabs says if the last button worked and how long it took, the log
shows the messages of the shared logger.
"""
import time
import tkinter as tk
from tkinter import ttk

from kernel.logger import drain
from ui.common import time_text
from ui.gui.dashboard_tab import DashboardTab
from ui.gui.files_tab import FilesTab
from ui.gui.io_tab import IOTab
from ui.gui.ipc_tab import IPCTab
from ui.gui.memory_tab import MemoryTab
from ui.gui.scheduler_tab import SchedulerTab
from ui.gui.sync_tab import SyncTab
from ui.gui.tests_tab import TestsTab
from ui.gui.timing_tab import TimingTab
from ui.gui.widgets import GRAY, GREEN, RED, set_style

TABS = {"scheduler": SchedulerTab, "sync": SyncTab, "ipc": IPCTab, "memory": MemoryTab,
        "files": FilesTab, "io": IOTab}
LOG_LINES = 500         # older lines are deleted, so a long session stays fast
# calls that only fill the tables of a tab: their time is not part of a button's time
TABLE_CALLS = ("list_processes", "status", "message_log", "stats", "memory_map", "ls", "device_status", "io_log")
LOG_COLORS = {"INFO": "black", "WARNING": "#B45309", "ERROR": "#B91C1C"}


class OSApp:
    def __init__(self, kernel):
        self.kernel = kernel
        self.root = tk.Tk()
        self.root.title("OS Simulation")
        width = min(1250, int(self.root.winfo_screenwidth() * 0.9))
        height = min(800, int(self.root.winfo_screenheight() * 0.88))
        self.root.geometry(f"{width}x{height}")
        set_style(self.root)

        top = ttk.Frame(self.root, padding=(10, 6))
        top.pack(fill="x")
        ttk.Label(top, text="OS Simulation", font=("Segoe UI", 15, "bold")).pack(side="left")
        self.status = tk.StringVar()
        ttk.Label(top, textvariable=self.status).pack(side="left", padx=16)
        ttk.Button(top, text="Refresh", command=self.refresh_current).pack(side="right")

        # log bar (packed before the tabs so it always stays visible)
        logs = ttk.Frame(self.root, padding=(8, 4))
        logs.pack(side="bottom", fill="x")
        row = ttk.Frame(logs)
        row.pack(fill="x")
        self.last_error = tk.StringVar()
        self.message = tk.StringVar(value="Ready. Open a tab and press Load example to start.")
        self.show_log = tk.BooleanVar(value=True)
        ttk.Checkbutton(row, text="Show log", variable=self.show_log, command=self.toggle_log).pack(side="right")
        self.message_label = ttk.Label(row, textvariable=self.message, font=("Segoe UI", 10, "bold"))
        self.message_label.pack(side="left")
        self.log = tk.Text(logs, height=3, font=("Consolas", 9), state="disabled")
        self.log.pack(fill="x")
        self.timings = {}           # (service, call) -> {"times", "last", "total", "slowest"} in ms
        self.action_ms = 0          # time of the system calls of the button that runs now
        self.action_failed = False
        for level, color in LOG_COLORS.items():
            self.log.tag_configure(level, foreground=color)

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=8)
        self.tabs = {}
        self.add_tab("dashboard", DashboardTab)
        for name in kernel.services:
            if name in TABS:
                self.add_tab(name, TABS[name])
        self.add_tab("tests", TestsTab)
        self.add_tab("timing", TimingTab)
        self.notebook.bind("<<NotebookTabChanged>>", lambda e: self.refresh_current())

        self.last_refresh = time.time()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.after_id = self.root.after(200, self.update_loop)

    def test_service(self, service):
        """Open the tests tab and run the tests of one service."""
        self.notebook.select(self.tabs["tests"])
        self.tabs["tests"].run(service)

    def add_tab(self, key, tab_class):
        tab = tab_class(self.notebook, self)
        self.notebook.add(tab, text=tab.title)
        self.tabs[key] = tab

    def call(self, service, call, args, on_ok=None, quiet=False):
        """Do one system call. If it worked, on_ok(data) is called, otherwise the error goes to the log bar."""
        start = time.perf_counter()
        res = self.kernel.syscall(service, call, **args)
        if not quiet:
            self.add_time(service, call, (time.perf_counter() - start) * 1000)
        if res["ok"]:
            if on_ok:
                on_ok(res["data"])
        elif not quiet:
            hint = "  (this process has finished, use another pid)" if "is terminated" in str(res["error"]) else ""
            self.error(f"{service}.{call}: {res['error']}{hint}")
        return res

    # ---------- time of every call and every button ----------
    def add_time(self, service, call, ms):
        t = self.timings.setdefault((service, call), {"times": 0, "last": 0, "total": 0, "slowest": 0})
        t["times"] += 1
        t["last"] = ms
        t["total"] += ms
        t["slowest"] = max(t["slowest"], ms)
        if call not in TABLE_CALLS:
            self.action_ms += ms

    def run_action(self, name, action):
        """Run the action of a button, then say if it worked and how long its system calls took."""
        self.action_ms, self.action_failed = 0, False
        self.last_error.set("")
        self.say(f"{name}: working...", GRAY)
        self.root.update_idletasks()        # show it now, some demos take a second
        try:
            action()
        except ValueError as e:             # like a letter in a number box
            self.error(str(e))
        if not self.action_failed:
            took = f" in {time_text(self.action_ms)}" if self.action_ms else ""
            self.say(f"\u2713 {name}: done{took}", GREEN)

    def say(self, text, color):
        self.message.set(text)
        self.message_label.configure(foreground=color)

    def toggle_log(self):
        if self.show_log.get():
            self.log.pack(fill="x")
        else:
            self.log.pack_forget()

    def update_loop(self):
        """Runs every 200 ms: show new log lines, refresh the open tab every 2 seconds."""
        try:
            self.write_log([(level, text) for level, name, text in drain() if level in LOG_COLORS])
            if time.time() - self.last_refresh > 2:
                self.last_refresh = time.time()
                tab = self.current_tab()
                if tab.auto_refresh:
                    tab.refresh(auto=True)
            self.status.set(f"{len(self.kernel.services)} services, {len(self.kernel.processes)} processes")
        finally:        # one error must not stop the refresh for good
            self.after_id = self.root.after(200, self.update_loop)

    def write_log(self, lines):
        """Add [(level, text), ...] to the log bar in one go."""
        if not lines:
            return
        self.log.configure(state="normal")
        for level, text in lines[-LOG_LINES:]:
            self.log.insert("end", text + "\n", level)
        extra = int(self.log.index("end-1c").split(".")[0]) - 1 - LOG_LINES
        if extra > 0:
            self.log.delete("1.0", f"{extra + 1}.0")
        self.log.configure(state="disabled")
        self.log.see("end")

    def error(self, text):
        self.last_error.set(text)
        self.action_failed = True
        self.say("\u2717 " + text, RED)
        self.write_log([("ERROR", time.strftime("%H:%M:%S") + " " + text)])

    def current_tab(self):
        return self.root.nametowidget(self.notebook.select())

    def refresh_current(self):
        self.current_tab().refresh()

    def close(self):
        self.root.after_cancel(self.after_id)
        self.root.destroy()


def run_gui(kernel):
    OSApp(kernel).root.mainloop()
