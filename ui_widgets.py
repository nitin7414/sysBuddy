import tkinter as tk
import customtkinter as ctk

# ── theme colors ─────────────────────────────────────────────────────────────
DARK_BG      = "#1a1a2e"
PANEL_BG     = "#16213e"
CARD_BG      = "#0f3460"
ACCENT       = "#7f77dd"
ACCENT2      = "#534ab7"
TEXT_PRIMARY = "#e8e8f0"
TEXT_MUTED   = "#888899"
GREEN        = "#1d9e75"
YELLOW       = "#ef9f27"
RED_COL      = "#e24b4a"

# ── fonts ──────────────────────────────────────────────────────────────────────
MONO_FONT    = ("Courier New", 12)
SANS_FONT    = ("Segoe UI", 12)
SANS_BOLD    = ("Segoe UI", 12, "bold")
TITLE_FONT   = ("Segoe UI", 18, "bold")
LABEL_FONT   = ("Segoe UI", 11)

# ── components ─────────────────────────────────────────────────────────────────
class RealTimeChart(ctk.CTkCanvas):
    def __init__(self, parent, max_points=40, line_color="#7f77dd", bg_color="#1a1a2e", grid_color="#16213e", text_color="#888899", **kwargs):
        super().__init__(parent, bg=bg_color, highlightthickness=0, **kwargs)
        self.max_points = max_points
        self.line_color = line_color
        self.grid_color = grid_color
        self.text_color = text_color
        self.data = [0.0] * max_points
        self.bind("<Configure>", lambda e: self.draw())

    def add_point(self, val):
        self.data.pop(0)
        self.data.append(float(val))
        self.draw()

    def draw(self):
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 10 or h < 10:
            return
        padding_left = 35
        padding_right = 10
        padding_top = 10
        padding_bottom = 20
        graph_w = w - padding_left - padding_right
        graph_h = h - padding_top - padding_bottom
        for pct in [0, 25, 50, 75, 100]:
            y = padding_top + graph_h - (pct / 100.0) * graph_h
            self.create_line(padding_left, y, w - padding_right, y, fill=self.grid_color, dash=(2, 2))
            self.create_text(padding_left - 8, y, text=f"{pct}%", fill=self.text_color, font=("Segoe UI", 9), anchor="e")
        self.create_line(padding_left, padding_top + graph_h, w - padding_right, padding_top + graph_h, fill=self.grid_color)
        points = []
        for i, val in enumerate(self.data):
            val = max(0.0, min(100.0, val))
            x = padding_left + (i / (self.max_points - 1)) * graph_w
            y = padding_top + graph_h - (val / 100.0) * graph_h
            points.append((x, y))
        if len(points) > 1:
            for i in range(len(points) - 1):
                self.create_line(points[i][0], points[i][1], points[i+1][0], points[i+1][1], 
                                 fill=self.line_color, width=2.5, smooth=True)

# ── helper generators ──────────────────────────────────────────────────────────
def create_card(parent, title: str = "") -> ctk.CTkFrame:
    frame = ctk.CTkFrame(parent, fg_color=PANEL_BG, corner_radius=12)
    if title:
        ctk.CTkLabel(frame, text=title,
                     font=ctk.CTkFont("Segoe UI", 13, "bold"),
                     text_color=ACCENT).pack(anchor="w", padx=16, pady=(12,0))
    return frame

def create_output_box(parent) -> ctk.CTkTextbox:
    box = ctk.CTkTextbox(parent, font=ctk.CTkFont("Segoe UI", 12),
                         fg_color=DARK_BG, text_color=TEXT_PRIMARY,
                         corner_radius=12, wrap="word")
    box.configure(state="disabled")
    return box

def write_textbox(box: ctk.CTkTextbox, text: str, clear: bool = True):
    box.configure(state="normal")
    if clear:
        box.delete("1.0", "end")
    box.insert("end", text)
    box.see("end")
    box.configure(state="disabled")

def append_textbox(box: ctk.CTkTextbox, text: str):
    write_textbox(box, text, clear=False)
