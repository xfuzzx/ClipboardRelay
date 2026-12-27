from __future__ import annotations

import queue
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
import sys
import os
from pathlib import Path
import threading
import shutil
import hashlib
import winreg

import pystray
import qrcode
from PIL import Image, ImageDraw

from clipboard_watcher import ClipboardWatcher
from core import History, Pairing
from server import Relay, lan_addresses
from netbird import connection as netbird_connection
from tls_setup import ensure_tls, tls_directory
from preferences import Preferences, NETBIRD_MODE

def icon_image():
    image = Image.new("RGB", (192, 192), "#17243a")
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((45, 37, 147, 161), radius=18, fill="#b9d8ff")
    draw.rounded_rectangle((72, 26, 120, 53), radius=9, fill="#72a9eb")
    for y in (78, 99, 120):
        draw.rounded_rectangle((63, y, 128, y + 7), radius=3, fill="#274761")
    return image


def startup_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as key:
            winreg.QueryValueEx(key, "ClipboardRelay")
        return True
    except FileNotFoundError:
        return False


def set_startup(enabled):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as key:
        if enabled:
            if not getattr(sys, "frozen", False):
                raise ValueError("Startup is available in the packaged application.")
            winreg.SetValueEx(key, "ClipboardRelay", 0, winreg.REG_SZ, f'"{sys.executable}"')
        else:
            try:
                winreg.DeleteValue(key, "ClipboardRelay")
            except FileNotFoundError:
                pass


class Window:
    def __init__(self, root, host, port, cert="", key="", use_saved=True):
        self.root = root
        self.history = History()
        self.pairing = Pairing(store=Path(os.environ.get("LOCALAPPDATA", Path.home())) /
                               "ClipboardRelay" / "trusted-devices.json")
        self.inbox = queue.Queue(maxsize=32)
        self.actions = queue.Queue()
        self.relay = Relay(self.history, self.pairing, self.inbox)
        self.port, self.cert, self.key = port, cert, key
        self.cert_host = host if cert else None
        self.preferences = Preferences(Path(os.environ.get("LOCALAPPDATA", Path.home())) /
                                       "ClipboardRelay" / "preferences.json")
        if use_saved:
            host = self.preferences.selected_host(host)
        self.addresses = [NETBIRD_MODE, *(lan_addresses() or ["127.0.0.1"])]
        if host not in self.addresses:
            self.addresses.insert(0, host)
        self.host = tk.StringVar(value=host)
        self.default_checked = tk.BooleanVar(value=bool(self.preferences.default))
        self.default_label = tk.StringVar()
        self.update_default_label()
        self.status = tk.StringVar()
        self.query = tk.StringVar()
        self.auto = tk.BooleanVar(value=False)
        self.startup = tk.BooleanVar(value=startup_enabled())
        self.closed = False
        self.netbird_checking = False
        self.bound_netbird = None
        root.title("Clipboard Relay")
        root.geometry("650x550")
        root.minsize(480, 400)
        root.configure(bg="#666662")
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(".", background="#666662", foreground="#f5f4f0", font=("Segoe UI", 10))
        style.configure("TButton", background="#51524d", padding=7)
        style.map("TButton", background=[("active", "#777870")])
        style.configure("Title.TLabel", font=("Segoe UI Semibold", 21))
        style.configure("Treeview", background="#484944", fieldbackground="#484944", foreground="#f5f4f0", rowheight=30)
        frame = ttk.Frame(root, padding=18)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Clipboard Relay", style="Title.TLabel").pack(anchor="w")
        ttk.Label(frame, text="Private network clipboard sharing").pack(anchor="w", pady=(0, 14))
        row = ttk.Frame(frame)
        row.pack(fill="x")
        ttk.Label(row, text="Network").pack(side="left", padx=(0, 8))
        combo = ttk.Combobox(row, textvariable=self.host, values=self.addresses, state="readonly", width=18)
        combo.pack(side="left")
        combo.bind("<<ComboboxSelected>>", self.change_host)
        ttk.Button(row, text="Pair phone", command=self.show_pair).pack(side="right")
        ttk.Button(row, text="Trusted devices", command=self.show_devices).pack(side="right", padx=6)
        defaults = ttk.Frame(frame)
        defaults.pack(fill="x", pady=(5, 0))
        ttk.Checkbutton(defaults, text="Make as default", variable=self.default_checked,
                        command=self.toggle_default).pack(side="left")
        ttk.Label(defaults, textvariable=self.default_label).pack(side="left", padx=8)
        ttk.Label(frame, textvariable=self.status, wraplength=560).pack(anchor="w", pady=8)
        ttk.Button(frame, text="Check NetBird", command=self.check_netbird).pack(anchor="w")
        ttk.Button(frame, text="Export HTTPS certificate for phone", command=self.export_ca).pack(anchor="w", pady=4)
        controls = ttk.Frame(frame)
        controls.pack(fill="x")
        ttk.Button(controls, text="Send Now", command=self.send_now).pack(side="left")
        self.pause_button = ttk.Button(controls, text="Pause / revoke", command=self.toggle_pause)
        self.pause_button.pack(side="left", padx=6)
        ttk.Checkbutton(controls, text="Auto sync", variable=self.auto, command=self.update_auto).pack(side="left")
        ttk.Checkbutton(controls, text="Start at login", variable=self.startup, command=self.toggle_startup).pack(side="right")
        ttk.Label(frame, text="History").pack(anchor="w", pady=(16, 4))
        ttk.Entry(frame, textvariable=self.query).pack(fill="x")
        self.query.trace_add("write", lambda *_: self.render())
        self.tree = ttk.Treeview(frame, columns=("text",), show="headings", selectmode="browse")
        self.tree.heading("text", text="Recent text")
        self.tree.pack(fill="both", expand=True, pady=8)
        self.tree.bind("<Double-1>", lambda _: self.copy_selected())
        bottom = ttk.Frame(frame)
        bottom.pack(fill="x")
        ttk.Button(bottom, text="Copy selected", command=self.copy_selected).pack(side="left")
        ttk.Button(bottom, text="Clear history", command=self.clear).pack(side="left", padx=6)
        ttk.Button(bottom, text="Set login password", command=self.set_login_password).pack(side="left")
        ttk.Button(bottom, text="Minimize to tray", command=root.withdraw).pack(side="right")
        self.start_relay()
        self.watcher = ClipboardWatcher(root, self.publish)
        self.watcher.enabled = self.auto.get()
        self.tray = pystray.Icon("ClipboardRelay", icon_image(), "Clipboard Relay",
            pystray.Menu(pystray.MenuItem("Open", lambda *_: self.actions.put("open"), default=True),
                         pystray.MenuItem("Pause / resume", lambda *_: self.actions.put("pause")),
                         pystray.MenuItem("Exit", lambda *_: self.actions.put("exit"))))
        self.tray.run_detached()
        root.protocol("WM_DELETE_WINDOW", root.withdraw)
        root.after(250, self.pump)
        root.after(30000, self.netbird_timer)

    def start_relay(self, netbird_result=None):
        try:
            host = self.host.get()
            network = None
            cert, key = self.cert, self.key
            if cert and host != self.cert_host:
                self.status.set("Custom certificate belongs to the launch address. Select it or relaunch.")
                return
            self.bound_netbird = None
            if host == NETBIRD_MODE:
                address, message = netbird_result or netbird_connection()
                if not address:
                    self.status.set(message + " Relay is stopped.")
                    return
                host, network = str(address.ip), address.network
                saved = self.preferences.default
                if saved and saved["mode"] == "netbird" and saved["address"] != host:
                    self.status.set("Saved NetBird address is unavailable. Untick Make as default to use the new address.")
                    return
                if not cert:
                    cert, key, _ = ensure_tls(host)
            self.relay.start(host, self.port, cert, key, peer_network=network)
            if network:
                self.bound_netbird = host
                self.status.set(self.relay.url + "  •  NetBird HTTPS")
            else:
                self.status.set(self.relay.url + ("  •  HTTPS" if self.cert else "  •  LAN: trusted networks only"))
        except (OSError, ValueError) as e:
            self.status.set(f"Server unavailable: {e}")

    def update_default_label(self):
        saved = self.preferences.default
        if saved:
            scheme = "https" if saved["mode"] == "netbird" else "http"
            self.default_label.set(f"Saved {scheme}://{saved['address']}")
        else:
            self.default_label.set("No saved address")

    def toggle_default(self):
        try:
            if self.default_checked.get():
                if self.cert and self.host.get() != NETBIRD_MODE:
                    raise ValueError("Custom HTTPS options must be supplied on each launch. Address saving is disabled for this mode.")
                if self.host.get() == NETBIRD_MODE:
                    address, message = netbird_connection()
                    if not address:
                        raise ValueError(message)
                    self.preferences.save("netbird", str(address.ip))
                else:
                    self.preferences.save("lan", self.host.get())
            else:
                self.preferences.save()
            self.update_default_label()
            if self.host.get() == NETBIRD_MODE and not self.relay.httpd:
                self.check_netbird()
        except (OSError, ValueError) as exc:
            self.default_checked.set(bool(self.preferences.default))
            messagebox.showerror("Default address", str(exc), parent=self.root)

    def export_ca(self):
        source = tls_directory() / "ClipboardRelay-CA.cer"
        if not source.is_file():
            messagebox.showinfo("HTTPS certificate", "Connect NetBird and check the connection first.", parent=self.root)
            return
        fingerprint = hashlib.sha256(source.read_bytes()).hexdigest().upper()
        if not messagebox.askokcancel("HTTPS certificate",
            "Export only the public CA certificate. Install it only on your own trusted devices.\n\n"
            "SHA-256: " + fingerprint, parent=self.root):
            return
        destination = filedialog.asksaveasfilename(parent=self.root, title="Export public CA certificate",
            initialfile="ClipboardRelay-CA.cer", defaultextension=".cer",
            filetypes=[("Certificate", "*.cer")])
        if destination:
            try:
                shutil.copyfile(source, destination)
                messagebox.showinfo("HTTPS certificate", "Public certificate exported. Transfer it securely to your phone.", parent=self.root)
            except OSError as exc:
                messagebox.showerror("HTTPS certificate", str(exc), parent=self.root)

    def check_netbird(self):
        if self.host.get() != NETBIRD_MODE:
            self.host.set(NETBIRD_MODE)
            self.change_host()
            return
        if self.netbird_checking:
            return
        self.netbird_checking = True
        def check():
            self.actions.put(("netbird", netbird_connection()))
        threading.Thread(target=check, daemon=True).start()

    def netbird_timer(self):
        if not self.closed:
            if self.host.get() == NETBIRD_MODE:
                self.check_netbird()
            self.root.after(30000, self.netbird_timer)

    def change_host(self, _=None):
        saved = self.preferences.default
        self.default_checked.set(bool(saved and self.preferences.selected_host("") == self.host.get()))
        self.relay.stop()
        self.start_relay()
        self.update_auto()

    def publish(self, text):
        if not self.pairing.paused:
            if self.history.add(text):
                self.render()

    def render(self):
        if not hasattr(self, "tree"):
            return
        self.tree.delete(*self.tree.get_children())
        for item in self.history.search(self.query.get()):
            self.tree.insert("", "end", iid=item.id, values=(item.text.replace("\n", " ")[:160],))

    def send_now(self):
        text = self.watcher.read()
        if text is not None:
            self.publish(text)
        else:
            self.status.set("No supported text on the clipboard.")

    def copy_selected(self):
        selected = self.tree.selection()
        if selected:
            item = next((x for x in self.history.search() if x.id == selected[0]), None)
            if item:
                self.root.clipboard_clear()
                self.root.clipboard_append(item.text)
                self.watcher.last = item.text

    def clear(self):
        self.history.clear()
        self.render()

    def show_devices(self):
        modal = tk.Toplevel(self.root)
        modal.title("Trusted devices")
        modal.configure(bg="#666662")
        ttk.Label(modal, text="Remembered phones").pack(padx=16, pady=10)
        tree = ttk.Treeview(modal, columns=("name", "expires"), show="headings", selectmode="browse")
        tree.heading("name", text="Device")
        tree.heading("expires", text="Expires")
        tree.pack(fill="both", expand=True, padx=16)
        from datetime import datetime
        def refresh():
            tree.delete(*tree.get_children())
            for device in self.pairing.list_devices():
                tree.insert("", "end", iid=device["id"], values=(device["name"],
                    datetime.fromtimestamp(device["expires"]).strftime("%Y-%m-%d")))
        def revoke():
            selected = tree.selection()
            if selected:
                try:
                    self.pairing.revoke(selected[0])
                    refresh()
                except OSError as exc:
                    messagebox.showerror("Trusted devices", str(exc), parent=modal)
        ttk.Button(modal, text="Revoke selected", command=revoke).pack(pady=12)
        refresh()

    def set_login_password(self):
        password = simpledialog.askstring("Set login password", "New password (8–256 characters). Use HTTPS or Tailscale when logging in.",
                                          show="*", parent=self.root)
        if password is None:
            return
        confirmation = simpledialog.askstring("Set login password", "Confirm password:", show="*", parent=self.root)
        if confirmation is None:
            return
        if password != confirmation:
            messagebox.showerror("Login password", "Passwords do not match.", parent=self.root)
            return
        try:
            self.pairing.set_password(password)
            messagebox.showinfo("Login password", "Password set. Existing sessions were revoked.", parent=self.root)
        except (ValueError, OSError) as exc:
            messagebox.showerror("Login password", str(exc), parent=self.root)

    def update_auto(self):
        self.watcher.enabled = self.auto.get() and not self.pairing.paused
        self.watcher.last = None

    def toggle_pause(self):
        self.pairing.pause(not self.pairing.paused)
        self.pause_button.configure(text="Resume" if self.pairing.paused else "Pause / revoke")
        self.update_auto()
        if self.pairing.paused:
            self.status.set("Paused. Sessions revoked.")
        elif self.relay.httpd:
            self.status.set(self.relay.url + "  •  Pair again")
        elif self.host.get() == NETBIRD_MODE:
            self.check_netbird()

    def toggle_startup(self):
        try:
            set_startup(self.startup.get())
        except (OSError, ValueError) as e:
            self.startup.set(not self.startup.get())
            messagebox.showerror("Startup", str(e), parent=self.root)

    def show_pair(self):
        if self.pairing.paused or not self.relay.url or not self.relay.httpd:
            return
        modal = tk.Toplevel(self.root)
        modal.title("Pair iPhone")
        modal.configure(bg="#666662")
        pin_label = ttk.Label(modal)
        pin_label.pack(padx=18, pady=8)
        canvas = tk.Canvas(modal, bg="white", highlightthickness=0)
        canvas.pack(padx=18, pady=8)
        ttk.Label(modal, text=self.relay.url).pack(padx=18, pady=8)
        ttk.Label(modal, text="Scan with iPhone Camera. PIN refreshes after pairing or expiry.").pack(padx=18, pady=8)
        current = None
        def refresh():
            nonlocal current
            if not modal.winfo_exists():
                return
            pin = self.pairing.code()
            if pin != current:
                current = pin
                qr = qrcode.QRCode(version=5, error_correction=qrcode.constants.ERROR_CORRECT_L,
                                   mask_pattern=0, border=4)
                qr.add_data(qrcode.util.QRData(self.relay.url + "/#pin=" + pin,
                                               mode=qrcode.util.MODE_8BIT_BYTE))
                qr.make(fit=True)
                matrix = qr.get_matrix()
                scale = 5
                canvas.configure(width=len(matrix)*scale, height=len(matrix)*scale)
                canvas.delete("all")
                for y, line in enumerate(matrix):
                    for x, dark in enumerate(line):
                        if dark:
                            canvas.create_rectangle(x*scale,y*scale,(x+1)*scale,(y+1)*scale,fill="black",outline="")
                pin_label.configure(text="PIN  " + pin)
            modal.after(1000, refresh)
        refresh()

    def pump(self):
        if self.closed:
            return
        try:
            while True:
                text = self.inbox.get_nowait()
                if not self.pairing.paused:
                    self.root.clipboard_clear()
                    self.root.clipboard_append(text)
                    self.watcher.last = text
                    self.publish(text)
        except queue.Empty:
            pass
        try:
            while True:
                action = self.actions.get_nowait()
                if isinstance(action, tuple) and action[0] == "netbird":
                    self.netbird_checking = False
                    if self.host.get() == NETBIRD_MODE:
                        address, message = action[1]
                        current = str(address.ip) if address else None
                        if current != self.bound_netbird or not self.relay.httpd:
                            self.relay.stop()
                            self.start_relay(action[1])
                    continue
                if action == "open":
                    self.root.deiconify()
                    self.root.lift()
                elif action == "pause":
                    self.toggle_pause()
                elif action == "exit":
                    self.close()
                    return
        except queue.Empty:
            pass
        self.root.after(250, self.pump)

    def close(self):
        self.closed = True
        self.pairing.pause(True)
        self.watcher.close()
        self.relay.stop()
        self.tray.stop()
        self.root.destroy()
