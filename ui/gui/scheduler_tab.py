"""CPU Scheduling tab: create processes, run an algorithm, Gantt chart, compare algorithms."""
import random
from tkinter import ttk

from ui.common import ALGORITHMS, gantt_items
from ui.gui.base_tab import BaseTab
from ui.gui.widgets import BarChart, GanttChart, Table, add_choice, add_entry, number
from ui.service_tests import WORKLOAD


class SchedulerTab(BaseTab):
    title = "CPU Scheduling"
    service = "scheduler"
    example_text = "4 processes, then all algorithms compared. Press Run to see the Gantt chart."
    auto_refresh = True

    def build(self):
        row = self.box("New process")
        self.name = add_entry(row, "name", "P1")
        self.burst = add_entry(row, "burst", 5)
        self.priority = add_entry(row, "priority", 0)
        self.arrival = add_entry(row, "arrival", 0)
        self.memory = add_entry(row, "memory", 0)
        self.button(row, "Create", self.create)
        self.button(row, "+5 random", self.add_random)

        tables = self.two_columns()
        tables.columnconfigure(0, weight=7)     # the process table has more columns
        tables.columnconfigure(1, weight=5)
        left = ttk.LabelFrame(tables, text="Processes", padding=6)
        left.grid(row=0, column=0, sticky="nsew")
        self.table = Table(left, height=3)
        self.table.pack(fill="both", expand=True)
        right = ttk.LabelFrame(tables, text="Results", padding=6)
        right.grid(row=0, column=1, sticky="nsew")
        self.results = Table(right, height=3)
        self.results.pack(fill="both", expand=True)
        self.results_box = right        # its title shows the averages

        row = self.box("Run")
        self.algorithm = add_choice(row, "algorithm", ALGORITHMS)
        self.quantum = add_entry(row, "quantum", 2)
        self.button(row, "Run", self.run)
        self.button(row, "Compare all algorithms", self.compare)
        self.button(row, "Same processes again", self.create_again)
        self.last_jobs = []         # the processes of the last run, for the button above
        self.button(row, "Kill selected", self.kill_selected)

        charts = self.two_columns()
        self.gantt = GanttChart(charts, height=125)
        self.gantt.grid(row=0, column=0, sticky="nsew")
        self.compare_chart = BarChart(charts, height=125)
        self.compare_chart.grid(row=0, column=1, sticky="nsew")

    def refresh(self, auto=False):
        self.call("list_processes", self.show_processes, quiet=auto)

    def show_processes(self, procs):
        columns = ["pid", "name", "state", "arrival_time", "burst_time", "priority", "memory_needed"]
        self.table.set_rows(["pid", "name", "state", "arrival", "burst", "priority", "memory"],
                            [[p[c] for c in columns] for p in procs])
        self.table.set_widths(40, 45, 88, 52, 45, 55, 58)

    def created(self, data):
        if data.get("note"):        # not enough memory: the process stays NEW for now
            self.app.error(f"pid {data['pid']} waits for memory: {data['note']}")
        self.refresh()

    def create(self):
        self.call("create_process", self.created, name=self.name.get(),
                  burst_time=number(self.burst, "burst"), priority=number(self.priority, "priority"),
                  arrival_time=number(self.arrival, "arrival"), memory_needed=number(self.memory, "memory"))
        self.name.set(f"P{len(self.kernel.processes) + 1}")

    def add_random(self):
        for i in range(5):
            self.call("create_process", self.created, name=f"job{i}",
                      burst_time=random.randint(1, 10), priority=random.randint(0, 5),
                      arrival_time=random.randint(0, 6), memory_needed=random.choice([50, 100, 200]))

    def load_example(self):
        for name, burst, priority, arrival in WORKLOAD:
            self.call("create_process", self.created, name=name, burst_time=burst,
                      priority=priority, arrival_time=arrival)
        self.compare()

    def kill_selected(self):
        row = self.table.selected_row()
        if not row:
            raise ValueError("select a process first")
        self.call("kill", lambda d: self.refresh(), pid=int(row[0]))

    def create_again(self):
        """Run ends the processes. Create the same ones again, to try another algorithm on them."""
        if not self.last_jobs:
            raise ValueError("press Run first, then you can create the same processes again")
        for p in self.last_jobs:
            self.call("create_process", self.created, name=p["name"], burst_time=p["burst_time"],
                      priority=p["priority"], arrival_time=p["arrival_time"], memory_needed=p["memory_needed"])

    def run(self):
        algo = self.algorithm.get()
        self.call("run", lambda data: self.show_run(algo, data), algorithm=algo,
                  quantum=number(self.quantum, "quantum"))

    def show_run(self, algo, data):
        pids = [p["pid"] for p in data["processes"]]
        self.last_jobs = [p for p in self.kernel.list_processes() if p["pid"] in pids]
        self.gantt.draw(f"{algo} - Gantt chart", gantt_items(data))
        columns, keys = ["pid", "name", "waiting", "turnaround"], ["pid", "name", "waiting_time", "turnaround_time"]
        widths = [45, 50, 65, 85]
        if "predicted_burst" in data["processes"][0]:       # AI on: what SJF / SRTF ordered by
            columns, keys, widths = columns + ["AI burst"], keys + ["predicted_burst"], widths + [60]
        self.results.set_rows(columns, [[p[k] for k in keys] for p in data["processes"]])
        self.results.set_widths(*widths)
        self.results_box.configure(text=f"Results: avg waiting {data['avg_waiting']}, "
                                        f"avg turnaround {data['avg_turnaround']}")
        self.refresh()

    def compare(self):
        self.call("compare", self.show_compare, quantum=number(self.quantum, "quantum"))

    def show_compare(self, table):
        # table = {"SJF": {"avg_waiting": 7.75, "avg_turnaround": 14.25}, ...}
        algos = list(table)
        self.results_box.configure(text="Results: average times")
        self.compare_chart.draw("Algorithm comparison", algos, [
            ("avg waiting", [table[a]["avg_waiting"] for a in algos], "#4C78A8"),
            ("avg turnaround", [table[a]["avg_turnaround"] for a in algos], "#F58518")])
        self.results.set_rows(["algorithm", "avg_waiting", "avg_turnaround"],
                              [[a, table[a]["avg_waiting"], table[a]["avg_turnaround"]] for a in algos])
