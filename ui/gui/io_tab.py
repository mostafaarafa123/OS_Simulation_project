"""I/O tab: request a device, see which devices are busy, request log."""
from ui.common import IO_DEVICES
from ui.gui.base_tab import BaseTab
from ui.gui.widgets import Table, add_choice, add_entry, number


class IOTab(BaseTab):
    title = "I/O"
    service = "io"
    example_text = "3 pids ask for the printer and one for the disk. Watch the queue get shorter."
    auto_refresh = True     # the device threads change things, so refresh every 2 s

    def build(self):
        row = self.box("Request a device")
        self.pid = add_entry(row, "pid", 201)
        self.device = add_choice(row, "device", IO_DEVICES)
        self.duration = add_entry(row, "duration", 1.5)
        self.button(row, "Request", self.request)
        self.devices = Table(self.box("Devices"), height=3)
        self.devices.pack(fill="both", expand=True)
        self.log_table = Table(self.box("Request log", expand=True), height=5)
        self.log_table.pack(fill="both", expand=True)

    def refresh(self, auto=False):
        self.call("device_status", self.show_devices, quiet=auto)
        self.call("io_log", self.show_log, quiet=auto)

    def show_log(self, log):
        """The request log plus the total time (waiting + the I/O itself) of finished requests."""
        self.log_table.set_rows(["pid", "device", "status", "waited (s)", "I/O time (s)", "total (s)"],
                                [[r["pid"], r["device"], r["status"], r["wait_time"], r["duration"],
                                  round(r["wait_time"] + r["duration"], 2) if r["status"] == "done" else None]
                                 for r in log])

    def show_devices(self, devices):
        rows = [[name, "BUSY" if d["busy"] else "free", d.get("current") or "-", d.get("queue", [])]
                for name, d in devices.items()]
        self.devices.set_rows(["device", "state", "serving", "queue"], rows)

    def load_example(self):
        for pid, device, duration in ((101, "printer", 4), (102, "printer", 3), (103, "printer", 2), (104, "disk", 5)):
            self.call("request_io", pid=pid, device=device, duration=duration)
        self.refresh()

    def request(self):
        self.call("request_io", lambda d: self.refresh(), pid=number(self.pid, "pid"),
                  device=self.device.get(), duration=number(self.duration, "duration"))
