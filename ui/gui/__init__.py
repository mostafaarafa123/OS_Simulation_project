"""GUI package (Mostafa Tayel). main.py calls run_gui(kernel)."""
try:
    from ui.gui.app import OSApp, run_gui
except ImportError as error:      # Python without tkinter: main.py then opens the CLI
    reason = str(error)

    def run_gui(kernel):
        raise NotImplementedError(f"GUI not available ({reason})")
