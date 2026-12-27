import queue
import time
import tkinter as tk

MAX_TEXT = 64 * 1024


class ClipboardWatcher:
    """Runs on the Tk thread. Poll only while enabled; coalesce rapid changes."""
    def __init__(self, root: tk.Tk, callback):
        self.root = root
        self.callback = callback
        self.enabled = False
        self.closed = False
        self.pending = None
        self.changed = 0.0
        self.last = None
        self.timer = root.after(500, self.tick)

    def read(self):
        try:
            text = self.root.clipboard_get()
            return text if len(text.encode("utf-8")) <= MAX_TEXT else None
        except tk.TclError:
            return None

    def tick(self):
        if self.closed:
            return
        if self.enabled:
            text = self.read()
            now = time.monotonic()
            if text != self.pending:
                self.pending, self.changed = text, now
            elif text is not None and text != self.last and now - self.changed >= .6:
                self.last = text
                self.callback(text)
        self.timer = self.root.after(500, self.tick)

    def close(self):
        self.closed = True
        self.root.after_cancel(self.timer)
