"""Files tab: browse the simulated disk, open / edit / save files, create, rename, copy, move, delete."""
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from ui.gui.base_tab import BaseTab
from ui.gui.widgets import Table


class FilesTab(BaseTab):
    title = "Files"
    service = "files"
    example_text = "Makes the folder example with 2 files and opens one. Change the text and press Save."

    def build(self):
        top = ttk.Frame(self.body)
        top.pack(fill="x")
        self.button(top, "Up", self.go_up)
        ttk.Label(top, text="folder").pack(side="left", padx=4)
        self.folder = tk.StringVar(value=".")
        ttk.Entry(top, textvariable=self.folder, width=40).pack(side="left")
        self.button(top, "Go", self.refresh)

        main = self.two_columns()
        left = ttk.LabelFrame(main, text="Contents (double-click to open)", padding=6)
        left.grid(row=0, column=0, sticky="nsew")
        row1, row2 = ttk.Frame(left), ttk.Frame(left)
        row1.pack(fill="x")
        row2.pack(fill="x")
        for text, action in [("New file", self.new_file), ("New folder", self.new_folder), ("Rename", self.rename)]:
            self.button(row1, text, action)
        for text, action in [("Copy", self.copy), ("Move", self.move), ("Delete", self.delete)]:
            self.button(row2, text, action)
        self.table = Table(left, height=6)
        self.table.pack(fill="both", expand=True, pady=(4, 0))
        self.table.tree.bind("<Double-1>", lambda e: self.open_selected())

        right = ttk.LabelFrame(main, text="Editor", padding=6)
        right.grid(row=0, column=1, sticky="nsew")
        row = ttk.Frame(right)
        row.pack(fill="x")
        self.open_path = tk.StringVar()
        ttk.Label(row, textvariable=self.open_path, font=("Segoe UI", 10, "bold")).pack(side="left")
        self.button(row, "Save", self.save)
        self.editor = tk.Text(right, wrap="word", font=("Consolas", 10))
        self.editor.pack(fill="both", expand=True)

    # ---------- helpers ----------
    def full_path(self, name):
        folder = self.folder.get().strip()
        return name if folder in ("", ".") else folder + "/" + name

    def selected(self):
        row = self.table.selected_row()
        if not row:
            raise ValueError("select a file or folder first")
        return row[0], row[1]      # name, type

    def ask(self, question, default=""):
        return simpledialog.askstring("Files", question, initialvalue=default, parent=self)

    def done(self, data):
        self.refresh()

    # ---------- listing ----------
    def refresh(self, auto=False):
        self.call("ls", self.table.show, quiet=auto, path=self.folder.get().strip() or ".")

    def go_up(self):
        folder = self.folder.get().strip()
        self.folder.set(folder.rsplit("/", 1)[0] if "/" in folder else ".")
        self.refresh()

    def open_selected(self):
        if not self.table.selected_row():       # double-click on a heading or an empty place
            return
        name, kind = self.selected()
        if kind == "dir":
            self.folder.set(self.full_path(name))
            self.refresh()
        else:
            self.open_file(self.full_path(name))

    def open_file(self, path):
        def show(content):
            self.open_path.set(path)
            self.editor.delete("1.0", "end")
            self.editor.insert("1.0", content)
        self.call("read", show, path=path)

    def load_example(self):
        self.call("mkdir", quiet=True, path="example")      # quiet: it may be there already
        for name, content in (("hello.txt", "Hello from the simulated disk."), ("notes.txt", "Change me and press Save.")):
            self.call("create", quiet=True, path=f"example/{name}", content=content)
        self.folder.set("example")
        self.refresh()
        self.open_file("example/notes.txt")

    # ---------- actions (the tests give the name directly, a user gets a dialog) ----------
    def save(self):
        if not self.open_path.get():
            raise ValueError("open a file first")
        self.call("write", self.done, path=self.open_path.get(), content=self.editor.get("1.0", "end-1c"))

    def new_file(self, name=None, content=""):
        name = name or self.ask("New file name:")
        if name:
            path = self.full_path(name)
            self.call("create", lambda d: (self.refresh(), self.open_file(path)), path=path, content=content)

    def new_folder(self, name=None):
        name = name or self.ask("New folder name:")
        if name:
            self.call("mkdir", self.done, path=self.full_path(name))

    def rename(self, new_name=None):
        name, _ = self.selected()
        new_name = new_name or self.ask(f"New name for {name}:", name)
        if new_name:
            self.call("rename", self.done, path=self.full_path(name), new_name=new_name)

    def copy(self, dst=None):
        src = self.full_path(self.selected()[0])
        dst = dst or self.ask(f"Copy {src} to:", src + ".copy")
        if dst:
            self.call("copy", self.done, src=src, dst=dst)

    def move(self, dst=None):
        src = self.full_path(self.selected()[0])
        dst = dst or self.ask(f"Move {src} to (folder or new path):")
        if dst:
            self.call("move", self.done, src=src, dst=dst)

    def delete(self, ask_first=True):
        path = self.full_path(self.selected()[0])
        if ask_first and not messagebox.askyesno("Delete", f"Delete {path}?", parent=self):
            return
        self.call("delete", self.done, path=path)
