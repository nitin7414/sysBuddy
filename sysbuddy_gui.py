#!/usr/bin/env python3
"""
SysBuddy GUI — Local System Assistant
Double-click to launch. No Python install needed (when built with PyInstaller).
"""

import os
import sys
import queue
import threading
import tkinter as tk
import customtkinter as ctk

# ── Import Custom Modules ──────────────────────────────────────────────────────
import config
import system_backend as backend
import panels
from ui_widgets import (
    DARK_BG, PANEL_BG, CARD_BG, ACCENT, ACCENT2, TEXT_PRIMARY, TEXT_MUTED,
    GREEN, RED_COL, SANS_FONT, TITLE_FONT
)

# ── Optional System Tray Support ───────────────────────────────────────────────
try:
    import pystray
    HAS_PYSTRAY = True
except ImportError:
    HAS_PYSTRAY = False

# ── Global CustomTkinter Theme Setup ───────────────────────────────────────────
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class SysBuddyApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("SysBuddy — System Assistant")
        self.geometry("1100x720")
        self.minsize(900, 600)
        self.configure(fg_color=DARK_BG)
        self._active_tab = None
        
        # Load local settings config
        self.config = config.load_config()
        
        # Thread-safe callback queue for Tkinter (enables calling GUI updates safely from background threads)
        self.callback_queue = queue.Queue()
        self.bind("<<ThreadCallback>>", self._process_thread_callbacks)
        
        self._build_ui()
        self.switch_tab("chat")
        
        # System tray bindings
        if HAS_PYSTRAY:
            self.protocol("WM_DELETE_WINDOW", self.withdraw_to_tray)
            self.setup_system_tray()
        else:
            self.protocol("WM_DELETE_WINDOW", self.quit_app)

    def setup_system_tray(self):
        if not HAS_PYSTRAY:
            return
        from PIL import Image, ImageDraw
        try:
            image = Image.new("RGB", (64, 64), "#1a1a2e")
            draw = ImageDraw.Draw(image)
            draw.ellipse((8, 8, 56, 56), fill="#7f77dd")
        except Exception:
            image = Image.new("RGB", (64, 64), "#7f77dd")

        def on_clicked(icon, item):
            if str(item) == "Open SysBuddy":
                self.after(0, self.restore_from_tray)
            elif str(item) == "Quick Disk Clean":
                disk_panel = self._panels.get("disk")
                if disk_panel:
                    self.after(0, lambda: self._run_bg(disk_panel._disk_scan_junk))
                self.after(0, self.restore_from_tray)
                self.after(200, lambda: self.switch_tab("disk"))
            elif str(item) == "Exit":
                icon.stop()
                self.after(0, self.quit_app)

        menu = pystray.Menu(
            pystray.MenuItem("Open SysBuddy", on_clicked),
            pystray.MenuItem("Quick Disk Clean", on_clicked),
            pystray.MenuItem("Exit", on_clicked)
        )
        self.tray_icon = pystray.Icon("SysBuddy", image, "SysBuddy Assistant", menu)
        threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def withdraw_to_tray(self):
        if not HAS_PYSTRAY or not hasattr(self, "tray_icon"):
            self.quit_app()
            return
        self.withdraw()
        try:
            self.tray_icon.notify("SysBuddy is now running in the background.", "Double-click the tray icon to open.")
        except Exception:
            pass

    def restore_from_tray(self):
        self.deiconify()
        self.focus_force()

    def quit_app(self):
        try:
            if hasattr(self, "tray_icon"):
                self.tray_icon.stop()
        except Exception:
            pass
        self.destroy()
        sys.exit(0)

    # ── Layout ────────────────────────────────────────────────────────────────

    def _build_ui(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # Sidebar navigation
        self.sidebar = ctk.CTkFrame(self, width=200, fg_color=PANEL_BG, corner_radius=0)
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)

        logo = ctk.CTkLabel(self.sidebar, text="⚙ SysBuddy",
                             font=ctk.CTkFont("Segoe UI", 20, "bold"),
                             text_color=ACCENT)
        logo.pack(pady=(24, 4), padx=16, anchor="w")
        sub = ctk.CTkLabel(self.sidebar, text="System Assistant",
                           font=ctk.CTkFont("Segoe UI", 11),
                           text_color=TEXT_MUTED)
        sub.pack(padx=16, anchor="w")

        sep = ctk.CTkFrame(self.sidebar, height=1, fg_color=CARD_BG)
        sep.pack(fill="x", padx=16, pady=16)

        self._tab_buttons = {}
        tabs = [
            ("chat",        "💬", "Chat Assistant"),
            ("disk",        "💾", "Disk & Space"),
            ("files",       "🔍", "File Finder"),
            ("hardware",    "🖥",  "Hardware"),
            ("install",     "📦", "Installer"),
            ("process",     "⚡", "Processes"),
            ("diagnostics", "🔧", "Diagnostics"),
            ("settings",    "⚙️", "Settings"),
        ]
        for tid, icon, label in tabs:
            btn = ctk.CTkButton(
                self.sidebar, text=f"  {icon}  {label}",
                anchor="w", height=42,
                fg_color="transparent", hover_color=CARD_BG,
                text_color=TEXT_MUTED, font=ctk.CTkFont("Segoe UI", 13),
                corner_radius=8,
                command=lambda t=tid: self.switch_tab(t)
            )
            btn.pack(fill="x", padx=10, pady=2)
            self._tab_buttons[tid] = btn

        # Theme toggle button at sidebar bottom
        ctk.CTkFrame(self.sidebar, height=1, fg_color=CARD_BG).pack(fill="x", padx=16, pady=16, side="bottom")
        self.theme_btn = ctk.CTkButton(
            self.sidebar, text="☀ Light Mode", height=34,
            fg_color="transparent", hover_color=CARD_BG,
            text_color=TEXT_MUTED, font=ctk.CTkFont("Segoe UI", 11),
            corner_radius=8, command=self._toggle_theme
        )
        self.theme_btn.pack(side="bottom", fill="x", padx=10, pady=4)
        self._dark = True

        # Main content area
        self.content = ctk.CTkFrame(self, fg_color=DARK_BG, corner_radius=0)
        self.content.grid(row=0, column=1, sticky="nsew")
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(0, weight=1)

        # Initialize sub-panels
        self._panels = {}
        self._panels["chat"]        = panels.ChatPanel(self.content, self)
        self._panels["disk"]        = panels.DiskPanel(self.content, self)
        self._panels["files"]       = panels.FileFinderPanel(self.content, self)
        self._panels["hardware"]    = panels.HardwarePanel(self.content, self)
        self._panels["install"]     = panels.InstallerPanel(self.content, self)
        self._panels["process"]     = panels.ProcessPanel(self.content, self)
        self._panels["diagnostics"] = panels.DiagnosticsPanel(self.content, self)
        self._panels["settings"]    = panels.SettingsPanel(self.content, self)

    def _toggle_theme(self):
        self._dark = not self._dark
        ctk.set_appearance_mode("dark" if self._dark else "light")
        self.theme_btn.configure(text="☀ Light Mode" if self._dark else "🌙 Dark Mode")

    def switch_tab(self, tab_id: str):
        if self._active_tab:
            self._panels[self._active_tab].grid_remove()
            self._tab_buttons[self._active_tab].configure(
                fg_color="transparent", text_color=TEXT_MUTED)
        self._panels[tab_id].grid(row=0, column=0, sticky="nsew", padx=20, pady=20)
        self._tab_buttons[tab_id].configure(fg_color=CARD_BG, text_color=TEXT_PRIMARY)
        self._active_tab = tab_id

    # ── Utilities ─────────────────────────────────────────────────────────────

    def _run_bg(self, fn, *args):
        threading.Thread(target=fn, args=args, daemon=True).start()

    def _confirm(self, title: str, message: str) -> bool:
        """Show a blocking confirm dialog. Returns True if user clicks Yes."""
        result = {"ok": False}
        dialog = ctk.CTkToplevel(self)
        dialog.title(title)
        dialog.geometry("420x200")
        dialog.resizable(False, False)
        dialog.configure(fg_color=PANEL_BG)
        dialog.grab_set()  # modal
        dialog.lift()
        dialog.focus_force()

        ctk.CTkLabel(dialog, text=title,
                     font=ctk.CTkFont("Segoe UI", 14, "bold"),
                     text_color=RED_COL).pack(pady=(20,4), padx=20)
        ctk.CTkLabel(dialog, text=message,
                     font=ctk.CTkFont("Segoe UI", 12),
                     text_color=TEXT_PRIMARY,
                     wraplength=380, justify="center").pack(pady=(0,20), padx=20)

        btn_row = ctk.CTkFrame(dialog, fg_color="transparent")
        btn_row.pack()
        ctk.CTkButton(btn_row, text="Cancel", width=110, height=36,
                      fg_color=CARD_BG, hover_color=ACCENT2,
                      font=ctk.CTkFont("Segoe UI", 12),
                      command=dialog.destroy).pack(side="left", padx=8)
        
        def _yes():
            result["ok"] = True
            dialog.destroy()
            
        ctk.CTkButton(btn_row, text="Yes, proceed", width=130, height=36,
                      fg_color=RED_COL, hover_color="#c03838",
                      font=ctk.CTkFont("Segoe UI", 12, "bold"),
                      command=_yes).pack(side="left", padx=8)

        dialog.wait_window()
        return result["ok"]

    def after(self, ms, func=None, *args):
        if threading.current_thread() is threading.main_thread():
            return super().after(ms, func, *args)
        else:
            self.callback_queue.put((super().after, (ms, func) + args, {}))
            try:
                self.event_generate("<<ThreadCallback>>", when="tail")
            except Exception:
                pass
            return None

    def _process_thread_callbacks(self, event=None):
        while not self.callback_queue.empty():
            try:
                fn, args, kwargs = self.callback_queue.get_nowait()
                fn(*args, **kwargs)
            except queue.Empty:
                break



if __name__ == "__main__":
    app = SysBuddyApp()
    app.mainloop()