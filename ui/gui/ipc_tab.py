"""IPC tab: message queue, shared memory, pipe, message log."""
import tkinter as tk
from tkinter import ttk

from ui.gui.base_tab import BaseTab
from ui.gui.widgets import Table, add_entry, number


class IPCTab(BaseTab):
    title = "IPC"
    service = "ipc"
    example_text = "Sends P2 three messages, then uses shared memory and the pipe. Press Receive to read them."
    auto_refresh = True

    def build(self):
        row = self.box("Message queue: send and receive")
        self.sender = add_entry(row, "from", 1)
        self.receiver = add_entry(row, "to", 2)
        self.message = add_entry(row, "message", "hello from P1")
        self.button(row, "Send", self.send)
        self.recv_pid = add_entry(row, "      pid", 2)
        self.button(row, "Receive", self.receive)

        row = self.box("Shared memory")
        self.shm_name = add_entry(row, "name", "seg1")
        self.shm_data = add_entry(row, "data", "shared value 42")
        self.button(row, "Write", self.shm_write)
        self.button(row, "Read", self.shm_read)

        row = self.box("Pipe")
        self.pipe_message = add_entry(row, "message", "ping")
        self.button(row, "Send through pipe", self.pipe)

        self.answer = tk.StringVar()
        ttk.Label(self.body, textvariable=self.answer, font=("Segoe UI", 10, "bold")).pack(anchor="w")
        self.table = Table(self.box("Message log", expand=True), height=4)
        self.table.pack(fill="both", expand=True)

    def refresh(self, auto=False):
        self.call("message_log", self.table.show, quiet=auto)

    def send(self):
        self.call("send", lambda d: self.refresh(), sender=number(self.sender, "from"),
                  receiver=number(self.receiver, "to"), message=self.message.get())

    def load_example(self):
        for text in ("first", "second", "third"):
            self.call("send", sender=1, receiver=2, message=text)
        self.shm_write()
        self.shm_read()
        self.pipe()
        self.refresh()

    def receive(self):
        def show(msg):
            self.answer.set("no messages" if msg is None else f"got from P{msg['from']}: {msg['content']}")
        self.call("receive", show, pid=number(self.recv_pid, "receive pid"))

    def shm_write(self):
        self.call("shm_write", lambda d: self.refresh(), name=self.shm_name.get(), data=self.shm_data.get())

    def shm_read(self):
        self.call("shm_read", lambda d: self.answer.set(f"shared memory = {d}"), name=self.shm_name.get())

    def pipe(self):
        self.call("pipe_send", lambda d: self.answer.set(f"pipe reply: {d}"), message=self.pipe_message.get())
