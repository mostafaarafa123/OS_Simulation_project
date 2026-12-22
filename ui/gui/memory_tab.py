"""Memory tab: allocate / free, memory bar, list of blocks, stats."""
import tkinter as tk
from tkinter import ttk

from ui.common import MEMORY_STRATEGIES, memory_blocks
from ui.gui.base_tab import BaseTab
from ui.gui.widgets import MemoryBar, Table, add_choice, add_entry, number
from ui.service_tests import make_holes


class MemoryTab(BaseTab):
    title = "Memory"
    service = "memory"
    example_text = "Makes 3 holes. Then allocate 100 KB with first, best and worst and compare the place."
    auto_refresh = True

    def build(self):
        row = self.box("Allocate / free")
        self.pid = add_entry(row, "pid", 201)
        self.size = add_entry(row, "size", 100)
        self.strategy = add_choice(row, "strategy", MEMORY_STRATEGIES)
        self.button(row, "Allocate", self.allocate)
        self.button(row, "Free pid", self.free)

        box = self.box("Memory map")
        self.bar = MemoryBar(box, height=100)
        self.bar.pack(fill="both", expand=True)
        self.stats = tk.StringVar()
        ttk.Label(box, textvariable=self.stats).pack(anchor="w")
        self.table = Table(self.box("Blocks", expand=True), height=5)
        self.table.pack(fill="both", expand=True)
        self.total = 1024

    def refresh(self, auto=False):
        self.call("stats", self.show_stats, quiet=auto)
        self.call("memory_map", self.show_map, quiet=auto)

    def show_stats(self, stats):
        self.total = stats["total"]
        self.stats.set("   ".join(f"{k}: {v}" for k, v in stats.items()))

    def show_map(self, data):
        blocks = memory_blocks(data)
        self.bar.draw(self.total, blocks)
        self.table.set_rows(["start", "size", "owner"],
                            [[s, z, "free" if p is None else f"pid {p}"] for s, z, p in blocks])

    def allocate(self):
        strategy = self.strategy.get()      # auto = None: the service decides
        self.call("allocate", lambda d: self.refresh(), pid=number(self.pid, "pid"),
                  size=number(self.size, "size"), strategy=None if strategy == "auto" else strategy)

    def load_example(self):
        for pid in (101, 102, 103, 104):        # still there from the last time
            self.call("free", quiet=True, pid=pid)
        make_holes(lambda pid, size: self.call("allocate", pid=pid, size=size, strategy="first"),
                   lambda pid: self.call("free", pid=pid))
        self.refresh()

    def free(self):
        self.call("free", lambda d: self.refresh(), pid=number(self.pid, "pid"))
