"""Small GUI pieces (Mostafa Tayel): table, input fields, and charts drawn on a tk.Canvas.

Charts are drawn by hand on a Canvas, so the GUI needs no extra library.
"""
import tkinter as tk
from tkinter import ttk

from ui.common import to_table

GREEN, RED, GRAY = "#15803D", "#B91C1C", "#6B7280"      # worked / failed / not important
BACKGROUND, BLUE = "#F3F6FA", "#2563EB"

COLORS = ["#4C78A8", "#F58518", "#54A24B", "#E45756", "#72B7B2", "#EECA3B", "#B279A2", "#9D755D"]


def set_style(root):
    """Colors and fonts of the whole window."""
    root.configure(bg=BACKGROUND)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=BACKGROUND, font=("Segoe UI", 10))
    style.configure("TLabelframe", bordercolor="#CBD5E1")
    style.configure("TLabelframe.Label", foreground="#1E3A8A", font=("Segoe UI", 10, "bold"))
    style.configure("TButton", background="#E2E8F0", padding=(8, 3), width=0)
    style.map("TButton", background=[("active", "#CBD5E1")])
    style.configure("Main.TButton", background=BLUE, foreground="white")
    style.map("Main.TButton", background=[("active", "#1D4ED8")])
    style.configure("TNotebook.Tab", padding=(9, 4), background="#E2E8F0")
    style.map("TNotebook.Tab", background=[("selected", BLUE)], foreground=[("selected", "white")])
    style.configure("Treeview", rowheight=21, fieldbackground="white", background="white")
    style.configure("Treeview.Heading", background="#E2E8F0", font=("Segoe UI", 9, "bold"))
    style.map("Treeview", background=[("selected", "#BFDBFE")], foreground=[("selected", "black")])


def color_of(pid):
    """Same color for the same pid everywhere."""
    return "#E5E7EB" if pid is None else COLORS[sum(map(ord, str(pid))) % len(COLORS)]


def add_entry(parent, label, default=""):
    """Label + text box next to each other. Returns the StringVar."""
    ttk.Label(parent, text=label).pack(side="left", padx=(6, 2))
    var = tk.StringVar(value=str(default))
    ttk.Entry(parent, textvariable=var, width=max(6, len(str(default)) + 3)).pack(side="left")
    return var


def add_choice(parent, label, options, wide=False):
    """Label + drop-down list. Returns the StringVar."""
    ttk.Label(parent, text=label).pack(side="left", padx=(6, 2))
    var = tk.StringVar(value=options[0])
    longest = max(len(o) for o in options) + 2
    box = ttk.Combobox(parent, textvariable=var, values=options, state="readonly", width=25 if wide else longest)
    box.pack(side="left", fill="x", expand=wide)        # wide: take the space that is left in the row
    return var


def number(var, name):
    """Read a number from a text box, with a clear error message if it is not a number."""
    try:
        return int(var.get())
    except ValueError:
        try:
            return float(var.get())
        except ValueError:
            raise ValueError(f"{name} must be a number")


class Table(ttk.Frame):
    """A Treeview with a scrollbar. show(data) fills it with any answer."""

    def __init__(self, parent, height=8, row_color=None):
        super().__init__(parent)
        self.tree = ttk.Treeview(self, show="headings", height=height)
        bar = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        self.row_color = row_color      # function: row -> text color (None = always black)
        self.shown = None       # what the table shows now, to skip a refresh that changes nothing

    def set_rows(self, columns, rows):
        new = (list(columns), [[str(v) for v in row] for row in rows])
        if new == self.shown:
            return
        if self.shown is None or self.shown[0] != new[0]:
            self.tree["columns"] = columns
            for c in columns:
                self.tree.heading(c, text=str(c).replace("_", " "))
                self.tree.column(c, width=max(60, 9 * len(str(c))), anchor="w")
        self.shown = new
        # remember the selected row (by its first column) and the scroll position
        selected, top = self.selected_row(), self.tree.yview()[0]
        self.tree.delete(*self.tree.get_children())
        for row in rows:
            item = self.tree.insert("", "end", values=["-" if v is None else v for v in row])
            if self.row_color:
                color = self.row_color(row)
                self.tree.tag_configure(color, foreground=color)
                self.tree.item(item, tags=(color,))
            if selected and str(self.tree.item(item, "values")[0]) == str(selected[0]):
                self.tree.selection_set(item)
        self.tree.yview_moveto(top)

    def set_widths(self, *widths):
        """Column widths in pixels, for a table with many columns in a small place."""
        for column, width in zip(self.tree["columns"], widths):
            self.tree.column(column, width=width)

    def show(self, data):
        if data == []:
            self.set_rows(["nothing here yet"], [])
        else:
            self.set_rows(*to_table(data))

    def selected_row(self):
        sel = self.tree.selection()
        return self.tree.item(sel[0], "values") if sel else None

    def select(self, number):
        """Select a row by its number (0 = the first) and scroll to it."""
        item = self.tree.get_children()[number]
        self.tree.selection_set(item)
        self.tree.see(item)

    def count(self):
        return len(self.tree.get_children())


class Chart(tk.Canvas):
    """Canvas that redraws itself when the window is resized."""

    def __init__(self, parent, height=200):
        super().__init__(parent, height=height, bg="white", highlightthickness=1,
                         highlightbackground="#D0D7DE")
        self.last_draw = None
        self.bind("<Configure>", lambda e: self.redraw())

    def draw(self, *args):
        if args == self.last_draw:      # nothing changed since the last refresh
            return
        self.last_draw = args
        self.redraw()

    def redraw(self):
        if self.last_draw is not None:
            self.delete("all")
            self.paint(*self.last_draw)

    def message(self, text):
        self.last_draw = None
        self.delete("all")
        self.create_text(self.winfo_width() // 2 or 150, self.winfo_height() // 2 or 50, text=text,
                         fill="gray", width=max(200, self.winfo_width() - 20))


class BarChart(Chart):
    """draw(title, labels, [(series name, values, color), ...])"""

    def paint(self, title, labels, series):
        w, h = max(self.winfo_width(), 200), max(self.winfo_height(), 100)
        top, bottom, left = 40, 32, 20
        self.create_text(w // 2, 12, text=title, font=("Segoe UI", 10, "bold"))
        biggest = max([v for _, values, _ in series for v in values] + [1])
        group = (w - 2 * left) / max(1, len(labels))
        bar = min(60, group * 0.8 / len(series))
        for i, label in enumerate(labels):
            x = left + i * group + (group - bar * len(series)) / 2
            for j, (name, values, color) in enumerate(series):
                y = h - bottom - (h - top - bottom) * values[i] / biggest
                self.create_rectangle(x + j * bar, y, x + (j + 1) * bar - 3, h - bottom, fill=color, outline="")
                self.create_text(x + j * bar + bar / 2, y - 8, text=str(values[i]), font=("Segoe UI", 8))
            self.create_text(left + i * group + group / 2, h - bottom + 10, text=label, font=("Segoe UI", 8))
        x = left
        for name, _, color in series:     # legend
            self.create_rectangle(x, h - 14, x + 10, h - 4, fill=color, outline="")
            self.create_text(x + 14, h - 9, text=name, anchor="w", font=("Segoe UI", 8))
            x += 30 + 7 * len(name)


class GanttChart(Chart):
    """draw(title, [(pid, start, end), ...])"""

    def paint(self, title, gantt):
        w, h = max(self.winfo_width(), 200), max(self.winfo_height(), 100)
        self.create_text(w // 2, 12, text=title, font=("Segoe UI", 10, "bold"))
        end_time = max(end for _, _, end in gantt) or 1
        scale = (w - 20) / end_time
        for pid, start, end in gantt:
            x0, x1 = 10 + start * scale, 10 + end * scale
            self.create_rectangle(x0, 30, x1, h - 30, fill=color_of(pid), outline="white")
            if x1 - x0 > 20:
                self.create_text((x0 + x1) / 2, h / 2, text=f"P{pid}", fill="white", font=("Segoe UI", 9, "bold"))
            self.create_text(x1, h - 20, text=str(end), font=("Segoe UI", 8))
        self.create_text(10, h - 20, text="0", font=("Segoe UI", 8))


class MemoryBar(Chart):
    """draw(total, [(start, size, pid), ...]) - colored blocks, grey free holes."""

    def paint(self, total, blocks):
        w, h = max(self.winfo_width(), 200), max(self.winfo_height(), 80)
        self.create_text(w // 2, 11, text=f"Memory ({total} KB)", font=("Segoe UI", 10, "bold"))
        scale = (w - 20) / (total or 1)
        for start, size, pid in blocks:
            x0, x1 = 10 + start * scale, 10 + (start + size) * scale
            self.create_rectangle(x0, 24, x1, h - 24, fill=color_of(pid), outline="white", width=2)
            if x1 - x0 > 30:
                label = f"free\n{size}" if pid is None else f"P{pid}\n{size}"
                self.create_text((x0 + x1) / 2, h / 2, text=label, justify="center", font=("Segoe UI", 8, "bold"))
            self.create_text(x0 + 2, h - 14, text=str(start), anchor="w", font=("Segoe UI", 7))
