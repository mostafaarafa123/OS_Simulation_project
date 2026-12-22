"""Timing tab: how long every system call took since the program started."""
from tkinter import ttk

from ui.common import time_text
from ui.gui.base_tab import BaseTab
from ui.gui.widgets import BarChart, Table

BARS = 8        # the chart shows the slowest calls only


class TimingTab(BaseTab):
    title = "Timing"
    ai_panel = False
    auto_refresh = True

    def build(self):
        row = self.box("Time of every system call you did in the tabs")
        self.button(row, "Clear", self.clear)
        ttk.Label(row, text="An I/O request returns at once, the I/O itself runs later: "
                            "see its total time in the I/O tab.").pack(side="left", padx=8)
        self.table = Table(self.box("Slowest first", expand=True), height=7)
        self.table.pack(fill="both", expand=True)
        self.chart = BarChart(self.box("Average time (ms)", expand=True), height=170)
        self.chart.pack(fill="both", expand=True)

    def refresh(self, auto=False):
        calls = sorted(self.app.timings.items(), key=lambda item: item[1]["total"] / item[1]["times"], reverse=True)
        self.table.set_rows(["service", "call", "times", "last", "average", "slowest"],
                            [[service, call, t["times"], time_text(t["last"]), time_text(t["total"] / t["times"]),
                              time_text(t["slowest"])] for (service, call), t in calls])
        if calls:
            self.chart.draw("", [call for (_, call), _ in calls[:BARS]],
                            [("average ms", [round(t["total"] / t["times"], 2) for _, t in calls[:BARS]], "#4C78A8")])
        else:
            self.chart.message("Nothing yet. Use the tabs, then come back.")

    def clear(self):
        self.app.timings.clear()
        self.refresh()
