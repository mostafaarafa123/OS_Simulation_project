"""Dashboard: status of every service + the shared process table."""
from tkinter import ttk

from kernel.process import State
from ui.gui.base_tab import BaseTab
from ui.gui.widgets import BarChart, Table


class DashboardTab(BaseTab):
    title = "Dashboard"
    ai_panel = False
    auto_refresh = True

    def build(self):
        ttk.Label(self.body, text="Open the tab of a service: Load example fills it with data, Run test checks "
                                  "one thing, and the Timing tab shows how long every call took.").pack(anchor="w")
        self.services = Table(self.box("Services"), height=6)
        self.services.pack(fill="both", expand=True)
        self.processes = Table(self.box("Process table", expand=True), height=3)
        self.processes.pack(fill="both", expand=True)
        self.chart = BarChart(self.box("Processes per state"), height=120)
        self.chart.pack(fill="both", expand=True)

    def refresh(self, auto=False):
        # one row per service, the rest of its status() dict as one text
        rows = []
        for name, st in self.kernel.status().items():
            last = st.get("last_run")
            if last:        # the scheduler gives a dict, show it as short text
                st["last_run"] = f"{last['algorithm']} (avg waiting {last['avg_waiting']})"
            details = [f"{k.replace('_', ' ')}: {v}" for k, v in st.items()
                       if k not in ("service", "ai_enabled", "algorithms") and v not in (None, [])]
            ai = {True: "on", False: "off"}.get(st.get("ai_enabled"), "-")      # "-" = no AI module
            rows.append([name, ai, ",   ".join(details)])
        self.services.set_rows(["service", "AI", "now"], rows)
        self.services.set_widths(110, 50, 800)
        procs = self.kernel.list_processes()
        self.processes.show(procs)
        counts = [sum(1 for p in procs if p["state"] == s) for s in State.ALL]
        self.chart.draw("", list(State.ALL), [("processes", counts, "#4C78A8")])
