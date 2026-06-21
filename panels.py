import os
import time
import re
import shutil
import tkinter as tk
import customtkinter as ctk
from pathlib import Path

# Try to import psutil if installed
try:
    import psutil
except ImportError:
    pass

import config
import system_backend as backend
from ui_widgets import (
    DARK_BG, PANEL_BG, CARD_BG, ACCENT, ACCENT2, TEXT_PRIMARY, TEXT_MUTED,
    GREEN, YELLOW, RED_COL, SANS_FONT, SANS_BOLD, LABEL_FONT, TITLE_FONT,
    create_card, create_output_box, write_textbox, append_textbox, RealTimeChart
)

# ══════════════════════════════════════════════════════════════════════════
# CHAT PANEL
# ══════════════════════════════════════════════════════════════════════════
class ChatPanel(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color=DARK_BG, corner_radius=0)
        self.app = app
        
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Header
        hdr = ctk.CTkFrame(self, fg_color=PANEL_BG, corner_radius=12, height=64)
        hdr.grid(row=0, column=0, sticky="ew", pady=(0,12))
        hdr.grid_propagate(False)
        ctk.CTkLabel(hdr, text="💬  Chat Assistant",
                     font=ctk.CTkFont("Segoe UI", 18, "bold"),
                     text_color=TEXT_PRIMARY).pack(side="left", padx=20, pady=16)
        ctk.CTkLabel(hdr, text="Type anything in plain English",
                     font=ctk.CTkFont("Segoe UI", 12),
                     text_color=TEXT_MUTED).pack(side="right", padx=20)

        # Chat history
        self.chat_box = ctk.CTkTextbox(self, font=ctk.CTkFont("Segoe UI", 13),
                                       fg_color=PANEL_BG, text_color=TEXT_PRIMARY,
                                       corner_radius=12, wrap="word", spacing1=4)
        self.chat_box.grid(row=1, column=0, sticky="nsew")
        self.chat_box.configure(state="disabled")
        self._chat_welcome()

        # Input row
        inp_row = ctk.CTkFrame(self, fg_color=DARK_BG, corner_radius=0)
        inp_row.grid(row=2, column=0, sticky="ew", pady=(12,0))
        inp_row.grid_columnconfigure(2, weight=1)

        self.chat_entry = ctk.CTkEntry(
            inp_row, placeholder_text="e.g.  free up space  |  find report file  |  check RAM  |  install ffmpeg",
            height=46, font=ctk.CTkFont("Segoe UI", 13),
            fg_color=PANEL_BG, border_color=ACCENT2, corner_radius=10)
        self.chat_entry.grid(row=0, column=0, sticky="ew", padx=(0,10))
        self.chat_entry.bind("<Return>", lambda e: self._chat_send())

        send_btn = ctk.CTkButton(inp_row, text="Send  ➤", width=110, height=46,
                                 fg_color=ACCENT2, hover_color=ACCENT,
                                 font=ctk.CTkFont("Segoe UI", 13, "bold"),
                                 corner_radius=10, command=self._chat_send)
        send_btn.grid(row=0, column=1)

        # Quick suggestion chips
        chips_frame = ctk.CTkFrame(self, fg_color=DARK_BG, corner_radius=0)
        chips_frame.grid(row=3, column=0, sticky="ew", pady=(10,0))
        chips = ["free up space","find report file","check RAM","install ffmpeg","show processes","disk usage"]
        for chip in chips:
            b = ctk.CTkButton(chips_frame, text=chip, height=28,
                              fg_color=CARD_BG, hover_color=ACCENT2,
                              text_color=TEXT_MUTED, font=ctk.CTkFont("Segoe UI", 11),
                              corner_radius=14,
                              command=lambda c=chip: self._chat_quick(c))
            b.pack(side="left", padx=4)

    def _chat_welcome(self):
        msg = ("Welcome to SysBuddy!\n\n"
               "I can help you with:\n"
               "  💾  Disk space — 'free up space', 'show disk usage'\n"
               "  🔍  Find files — 'find that report about sales 2023'\n"
               "  🖥  Hardware — 'check RAM and CPU', 'show system info'\n"
               "  📦  Software — 'install ffmpeg', 'uninstall vlc'\n"
               "  ⚡  Processes — 'show running processes', 'kill chrome'\n\n"
               "Just type in plain English below ↓\n"
               "─────────────────────────────────────────\n")
        self.chat_box.configure(state="normal")
        self.chat_box.insert("end", msg)
        self.chat_box.configure(state="disabled")

    def _chat_quick(self, text: str):
        self.chat_entry.delete(0, "end")
        self.chat_entry.insert(0, text)
        self._chat_send()

    def _chat_send(self):
        query = self.chat_entry.get().strip()
        if not query:
            return
        self.chat_entry.delete(0, "end")
        self._chat_append(f"\n▶  {query}\n")
        self._chat_append("   Processing...\n")
        self.app._run_bg(self._chat_process, query)

    def _chat_append(self, text: str):
        self.chat_box.configure(state="normal")
        self.chat_box.insert("end", text)
        self.chat_box.see("end")
        self.chat_box.configure(state="disabled")

    def _chat_process(self, query: str):
        intent = "unknown"
        llm_response = ""
        llm_parsed = False
        extracted_keywords = None
        extracted_pkg = None
        extracted_action = None
        extracted_process = None
        
        mode = self.app.config.get("mode", "local")
        if mode != "local":
            try:
                if mode == "groq_user":
                    api_key = self.app.config.get("groq_key", "")
                    if not api_key:
                        raise ValueError("Please configure your Groq API key in Settings first.")
                    resp = config.call_groq_api(api_key, query)
                elif mode == "groq_dev":
                    api_key = config.deobfuscate_key(config.DEV_GROQ_KEY_OBFUSCATED)
                    if not api_key:
                        raise ValueError("Developer API key is not configured.")
                    resp = config.call_groq_api(api_key, query)
                elif mode == "ollama":
                    url = self.app.config.get("ollama_url", "http://localhost:11434")
                    model = self.app.config.get("ollama_model", "llama3")
                    resp = config.call_ollama_api(url, model, query)
                
                intent = resp.get("intent", "unknown")
                llm_response = resp.get("response", "")
                llm_parsed = True
                
                params = resp.get("parameters", {})
                if intent == "file":
                    extracted_keywords = params.get("keywords")
                elif intent == "install":
                    extracted_pkg = params.get("pkg")
                    extracted_action = params.get("action")
                elif intent == "process":
                    extracted_process = params.get("process_name")
            except Exception as e:
                self.app.after(0, lambda: self._chat_append(f"\n⚠️ LLM API Error: {str(e)}\n   Falling back to local keyword parsing...\n"))
                intent = backend.detect_intent(query)
                llm_parsed = False
        else:
            intent = backend.detect_intent(query)

        result = ""
        
        if llm_parsed and intent == "unknown":
            result = f"🤖 {llm_response}\n"
        else:
            if llm_parsed and llm_response:
                self.app.after(0, lambda: self._chat_append(f"🤖 {llm_response}\n\n"))

            if intent == "disk":
                disks = backend.get_disk_info()
                lines = ["💾 Drives Status\n\n"]
                for d in disks:
                    warn = " (⚠️ Storage is running low!)" if d["pct"] > 85 else ""
                    lines.append(f"• Drive {d['mount']} is {d['pct']:.1f}% full: {backend.human(d['free'])} free out of {backend.human(d['total'])}{warn}\n")
                
                if "clean" in query or "free" in query or "junk" in query:
                    lines.append("\n🧹 Recommendations for Freeing Space\n")
                    t0 = time.perf_counter()
                    cleanable = backend.get_cleanable()
                    unused_files = backend.get_large_unused_files(min_size_mb=50, min_days=14)
                    elapsed = time.perf_counter() - t0
                    
                    has_items = False
                    if cleanable:
                        has_items = True
                        total_cache = sum(c[0] for c in cleanable)
                        lines.append(f"\n• Temporary Caches ({backend.human(total_cache)}): Safe to delete.\n")
                        for sz, path in cleanable[:3]:
                            lines.append(f"  - {os.path.basename(path)} ({backend.human(sz)})\n")
                    
                    if unused_files:
                        has_items = True
                        total_files = sum(f["size"] for f in unused_files)
                        lines.append(f"\n• Large Unused Files ({backend.human(total_files)}): Files over 50MB not opened for 14+ days.\n")
                        for f in unused_files[:3]:
                            lines.append(f"  - {f['name']} ({backend.human(f['size'])}) — last opened {f['days']} days ago\n")
                    
                    if has_items:
                        lines.append(f"\n✓ Found items in {elapsed:.2f}s. Head to the 'Disk & Space' tab to review and clean them up easily!")
                    else:
                        lines.append("\n🎉 Your system looks clean! No significant junk found.")
                else:
                    lines.append("\n📁 Largest Folders in your Home directory\n")
                    t0 = time.perf_counter()
                    big = backend.find_large_dirs(str(Path.home()), top=5)
                    elapsed = time.perf_counter() - t0
                    for sz, path in big:
                        days = backend.get_folder_last_used_days(path)
                        last_used = "active today" if days == 0 else (f"last used {days} days ago")
                        lines.append(f"• {os.path.basename(path)} — {backend.human(sz)} ({last_used})\n")
                    lines.append(f"\n(Scanned in {elapsed:.2f}s)")
                result = "".join(lines)

            elif intent == "file":
                keywords = extracted_keywords if (llm_parsed and extracted_keywords) else backend.extract_keywords(query)
                keywords = [k for k in keywords if k not in backend.FILE_SEARCH_SKIP_WORDS] if keywords else []
                if not keywords:
                    result = "  Please tell me what file you're looking for.\n  e.g.  find quarterly sales report\n"
                else:
                    t0 = time.perf_counter()
                    results = backend.search_files(keywords)
                    elapsed = time.perf_counter() - t0
                    lines = [f"── File Search Results for: {keywords} ──\n\n"]
                    if results:
                        for i, (score, path) in enumerate(results, 1):
                            tag = "✓" if score >= 85 else ("~" if score >= 70 else "?")
                            lines.append(f"  {i:2}. [{tag}] {score}%  {os.path.basename(path)}\n")
                            lines.append(f"       📁 {os.path.dirname(path)}\n")
                        lines.append(f"\n  Found {len(results)} matches in {elapsed:.2f}s\n")
                    else:
                        lines.append(f"  No files matching {keywords} found in {elapsed:.2f}s.\n")
                    result = "".join(lines)

            elif intent == "hardware":
                info = backend.get_hardware_info()
                lines = ["── System Hardware Specs ────────────────────\n\n"]
                for k, v in info.items():
                    lines.append(f"  • {k:<18} {v}\n")
                result = "".join(lines)

            elif intent == "install":
                if llm_parsed and extracted_pkg:
                    pkgs = [extracted_pkg]
                    action = extracted_action if extracted_action in ("install", "uninstall") else "install"
                else:
                    tokens = backend.extract_keywords(query)
                    action = "uninstall" if any(w in query.lower() for w in ("uninstall","remove")) else "install"
                    skip = {"install","uninstall","remove","update","upgrade","package","software","app","program"}
                    pkgs = [t for t in tokens if t not in skip]
                    
                pm = backend.detect_pm()
                if not pkgs:
                    result = "  No package name detected. Try: 'install ffmpeg'\n"
                elif not pm:
                    result = "  No package manager found on your system (apt, brew, dnf, pacman).\n"
                else:
                    lines = [f"── Software Installer ({action}) — {pm} ──\n\n"]
                    for pkg in pkgs:
                        already = shutil.which(pkg) is not None
                        if action == "install" and already:
                            where = shutil.which(pkg)
                            lines.append(f"  ✓ {pkg} is already installed at {where}\n")
                        elif action == "uninstall" and not already:
                            lines.append(f"  – {pkg} is not installed, skipping\n")
                        else:
                            cmd = (backend.PM_UNINSTALL if action == "uninstall" else backend.PM_INSTALL)[pm].format(p=pkg)
                            lines.append(f"  → Running command: {cmd}\n")
                            self.app.after(0, lambda l="".join(lines): self._chat_replace_last(l))
                            ok, cmd, out = backend.run_install(pkg, pm, action == "uninstall")
                            lines.append(f"  {'✓' if ok else '✗'} {pkg} {'succeeded' if ok else 'failed'}\n")
                            if not ok:
                                lines.append(f"    {out[:250]}\n")
                    result = "".join(lines)

            elif intent == "process":
                proc_to_kill = extracted_process if (llm_parsed and extracted_process) else None
                if not proc_to_kill:
                    words = query.lower().split()
                    if "kill" in words:
                        idx = words.index("kill")
                        if idx + 1 < len(words):
                            proc_to_kill = words[idx + 1]
                    elif "stop" in words:
                        idx = words.index("stop")
                        if idx + 1 < len(words):
                            proc_to_kill = words[idx + 1]
                
                if proc_to_kill:
                    is_pid = proc_to_kill.isdigit()
                    pid_val = int(proc_to_kill) if is_pid else None
                    killed = []
                    
                    # We need psutil for process info
                    try:
                        for p in psutil.process_iter(["pid", "name"]):
                            try:
                                if is_pid:
                                    if p.info["pid"] == pid_val:
                                        p.kill()
                                        killed.append(f"{p.info['name']} (PID {p.info['pid']})")
                                        break
                                else:
                                    if proc_to_kill.lower() in p.info["name"].lower():
                                        p.kill()
                                        killed.append(f"{p.info['name']} (PID {p.info['pid']})")
                            except (psutil.NoSuchProcess, psutil.AccessDenied):
                                pass
                    except NameError:
                        result = "⚠️ psutil library is not available. Cannot stop processes.\n"
                        
                    if not result:
                        if killed:
                            result = "🧹 Stopped processes:\n" + "".join(f"  ✓ {k}\n" for k in killed)
                        else:
                            result = f"❌ No process matching '{proc_to_kill}' was found running.\n"
                else:
                    procs = backend.get_top_processes(12)
                    lines = ["── Running Processes (by CPU) ───────────────\n\n"]
                    lines.append(f"  {'PID':<8} {'Name':<25} {'CPU%':>6}  {'RAM':>10}\n")
                    lines.append("  " + "─" * 54 + "\n")
                    for p in procs:
                        mem = (p.get("memory_info") or type("", (), {"rss": 0})()).rss
                        lines.append(f"  {p['pid']:<8} {p['name']:<25} "
                                     f"{p.get('cpu_percent',0) or 0:>5.1f}%  {backend.human(mem):>10}\n")
                    result = "".join(lines)
            else:
                result = "  I'm not sure how to help with that request. Please try another query.\n"

        self.app.after(0, lambda r=result: self._chat_replace_processing(r))

    def _chat_replace_last(self, text: str):
        self.chat_box.configure(state="normal")
        content = self.chat_box.get("1.0", "end")
        if "   Processing...\n" in content:
            idx = content.rfind("   Processing...\n")
            self.chat_box.delete(f"1.0 + {idx}c", "end-1c")
        self.chat_box.insert("end", text)
        self.chat_box.see("end")
        self.chat_box.configure(state="disabled")

    def _chat_replace_processing(self, result: str):
        self.chat_box.configure(state="normal")
        content = self.chat_box.get("1.0", "end")
        if "   Processing...\n" in content:
            idx = content.rfind("   Processing...\n")
            self.chat_box.delete(f"1.0 + {idx}c",
                                 f"1.0 + {idx + len('   Processing...' + chr(10))}c")
        self.chat_box.insert("end", result + "\n─────────────────────────────────────────\n")
        self.chat_box.see("end")
        self.chat_box.configure(state="disabled")

# ══════════════════════════════════════════════════════════════════════════
# DISK PANEL
# ══════════════════════════════════════════════════════════════════════════
class DiskPanel(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color=DARK_BG, corner_radius=0)
        self.app = app
        
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        hdr = ctk.CTkFrame(self, fg_color=PANEL_BG, corner_radius=12, height=64)
        hdr.grid(row=0, column=0, sticky="ew", pady=(0,12))
        hdr.grid_propagate(False)
        ctk.CTkLabel(hdr, text="💾  Disk & Space",
                     font=ctk.CTkFont("Segoe UI", 18, "bold"),
                     text_color=TEXT_PRIMARY).pack(side="left", padx=20, pady=16)

        btn_row = ctk.CTkFrame(hdr, fg_color="transparent")
        btn_row.pack(side="right", padx=20, pady=10)
        for label, cmd in [("Refresh", lambda: self.app._run_bg(self._disk_refresh)),
                            ("Scan Junk", lambda: self.app._run_bg(self._disk_scan_junk))]:
            ctk.CTkButton(btn_row, text=label, width=100, height=36,
                          fg_color=ACCENT2, hover_color=ACCENT,
                          font=ctk.CTkFont("Segoe UI", 12),
                          corner_radius=8, command=cmd).pack(side="left", padx=4)

        self.disk_out = create_output_box(self)
        self.disk_out.grid(row=1, column=0, sticky="nsew")
        self.app._run_bg(self._disk_refresh)

    def _disk_refresh(self):
        self.app.after(0, lambda: write_textbox(self.disk_out, "Scanning system drives and folder usage...\n"))
        disks = backend.get_disk_info()
        lines = ["💾 Drives Status\n\n"]
        for d in disks:
            warn = " (⚠️ Storage is running low!)" if d["pct"] > 85 else ""
            lines.append(f"• Drive {d['mount']} is {d['pct']:.1f}% full.\n")
            lines.append(f"  Available space: {backend.human(d['free'])} free out of {backend.human(d['total'])}{warn}\n\n")

        lines.append("\n📁 Largest Folders in your Home directory\n")
        lines.append("These directories are using the most space. Here is when they were last used:\n\n")
        big = backend.find_large_dirs(str(Path.home()), top=6)
        for sz, path in big:
            days = backend.get_folder_last_used_days(path)
            if days == 0:
                last_used_str = "active today"
            elif days == 1:
                last_used_str = "last used yesterday"
            else:
                last_used_str = f"last used {days} days ago"
            lines.append(f"• {os.path.basename(path)}: {backend.human(sz)} ({last_used_str})\n")
            lines.append(f"  Location: {path}\n\n")
            
        self.app.after(0, lambda: write_textbox(self.disk_out, "".join(lines)))

    def _disk_scan_junk(self):
        self.app.after(0, lambda: write_textbox(self.disk_out, "Scanning for temporary files and large unused items...\n"))
        t0 = time.perf_counter()
        
        cleanable = backend.get_cleanable()
        unused_files = backend.get_large_unused_files(min_size_mb=50, min_days=14)
        elapsed = time.perf_counter() - t0
        
        lines = ["🧹 Recommendations for Freeing Space\n\n"]
        has_items = False
        total_cache_size = sum(c[0] for c in cleanable)
        total_files_size = sum(f["size"] for f in unused_files)
        total_reclaimed = total_cache_size + total_files_size
        
        if cleanable:
            has_items = True
            lines.append(f"1. Temporary System & App Caches — {backend.human(total_cache_size)} can be reclaimed:\n")
            lines.append("   (These are temporary logs, web caches, and update files. Safe to delete.)\n")
            for sz, path in cleanable:
                lines.append(f"   • {os.path.basename(path)} ({backend.human(sz)}) at {path}\n")
            lines.append("\n")
            
        if unused_files:
            has_items = True
            lines.append(f"2. Large Unused Files — {backend.human(total_files_size)} can be reclaimed:\n")
            lines.append("   (These files are larger than 50MB and haven't been opened for at least 14 days.)\n")
            for f in unused_files:
                days = f["days"]
                if days == 0:
                    last_used_str = "today"
                elif days == 1:
                    last_used_str = "yesterday"
                else:
                    last_used_str = f"{days} days ago"
                lines.append(f"   • {f['name']} ({backend.human(f['size'])}) — last opened {last_used_str}\n")
                lines.append(f"     Location: {f['path']}\n")
            lines.append("\n")
            
        if not has_items:
            lines.append("🎉 Great job! Your system looks clean. No significant junk or large unused files found.\n")
            self.app.after(0, lambda: write_textbox(self.disk_out, "".join(lines)))
            self.app.after(0, self._hide_clean_btn)
            return

        lines.append(f"Total space you can reclaim: {backend.human(total_reclaimed)} (Scan completed in {elapsed:.2f}s)\n\n")
        lines.append("⚠️ Click the \"Clean Now\" button below to start cleaning up. You will be prompted to confirm each item before it is moved to the Trash.\n")
        
        self.app.after(0, lambda: write_textbox(self.disk_out, "".join(lines)))
        
        all_cleanable_items = []
        for sz, path in cleanable:
            all_cleanable_items.append({"path": path, "size": sz, "type": "Temporary Cache"})
        for f in unused_files:
            all_cleanable_items.append({"path": f["path"], "size": f["size"], "type": "Large File"})
            
        self.app.after(0, lambda: self._show_clean_confirm_btn(all_cleanable_items))

    def _show_clean_confirm_btn(self, cleanable):
        if hasattr(self, "_clean_now_btn") and self._clean_now_btn.winfo_exists():
            self._clean_now_btn.destroy()
        self._clean_now_btn = ctk.CTkButton(
            self, text="🗑  Clean Now (with confirmation)", height=38,
            fg_color=RED_COL, hover_color="#c03838",
            font=ctk.CTkFont("Segoe UI", 12, "bold"), corner_radius=8,
            command=lambda: self.app._run_bg(self._do_clean, cleanable))
        self._clean_now_btn.grid(row=2, column=0, sticky="ew", pady=(8,0))

    def _hide_clean_btn(self):
        if hasattr(self, "_clean_now_btn") and self._clean_now_btn.winfo_exists():
            self._clean_now_btn.destroy()

    def _do_clean(self, items):
        results = []
        for item in items:
            path = item["path"]
            sz = item["size"]
            itype = item["type"]
            
            confirmed = self.app._confirm(
                "Confirm Delete",
                f"Delete this {itype}?\n\n{path}\n\nSize: {backend.human(sz)}\n\nThis will be moved to the Trash (not permanently deleted)."
            )
            if confirmed:
                ok, note = backend.move_to_trash(path)
                results.append(f"✓ {os.path.basename(path)} ({itype}) -> {note}\n")
            else:
                results.append(f"– Skipped: {os.path.basename(path)}\n")
        msg = "🧹 Cleanup Results\n\n" + "".join(results)
        self.app.after(0, lambda: write_textbox(self.disk_out, msg))
        self._hide_clean_btn()

# ══════════════════════════════════════════════════════════════════════════
# FILE FINDER PANEL
# ══════════════════════════════════════════════════════════════════════════
class FileFinderPanel(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color=DARK_BG, corner_radius=0)
        self.app = app
        
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        hdr = ctk.CTkFrame(self, fg_color=PANEL_BG, corner_radius=12, height=64)
        hdr.grid(row=0, column=0, sticky="ew", pady=(0,12))
        hdr.grid_propagate(False)
        ctk.CTkLabel(hdr, text="🔍  NLP File Finder",
                     font=ctk.CTkFont("Segoe UI", 18, "bold"),
                     text_color=TEXT_PRIMARY).pack(side="left", padx=20, pady=16)
        ctk.CTkLabel(hdr, text="Describe the file in your own words",
                     font=ctk.CTkFont("Segoe UI", 12),
                     text_color=TEXT_MUTED).pack(side="right", padx=20)

        inp_row = ctk.CTkFrame(self, fg_color=DARK_BG)
        inp_row.grid(row=1, column=0, sticky="ew", pady=(0,12))
        inp_row.grid_columnconfigure(0, weight=1)

        self.file_entry = ctk.CTkEntry(
            inp_row, placeholder_text="e.g.  quarterly sales report  |  budget spreadsheet 2023  |  python project",
            height=46, font=ctk.CTkFont("Segoe UI", 13),
            fg_color=PANEL_BG, border_color=ACCENT2, corner_radius=10)
        self.file_entry.grid(row=0, column=0, sticky="ew", padx=(0,10))
        self.file_entry.bind("<Return>", lambda e: self.app._run_bg(self._file_search))

        ctk.CTkButton(inp_row, text="Search  🔍", width=130, height=46,
                      fg_color=ACCENT2, hover_color=ACCENT,
                      font=ctk.CTkFont("Segoe UI", 13, "bold"),
                      corner_radius=10,
                      command=lambda: self.app._run_bg(self._file_search)).grid(row=0, column=1)

        self.file_out = create_output_box(self)
        self.file_out.grid(row=2, column=0, sticky="nsew")
        write_textbox(self.file_out,
                      "Type some words you remember from the filename above and press Search.\n\n"
                      "Works even with partial, out-of-order words.\n"
                      "Results are ranked by match confidence.\n")

    def _file_search(self):
        query = self.file_entry.get().strip()
        if not query:
            return
        keywords = backend.extract_keywords(query)
        keywords = [k for k in keywords if k not in backend.FILE_SEARCH_SKIP_WORDS]
        if not keywords:
            self.app.after(0, lambda: write_textbox(self.file_out, "Please enter descriptive words about the file.\n"))
            return
        self.app.after(0, lambda: write_textbox(self.file_out,
                   f"Searching for: {keywords}\nScanning files in parallel...\n"))
        t0 = time.perf_counter()
        results = backend.search_files(keywords)
        elapsed = time.perf_counter() - t0
        lines = [f"── Results for: {keywords} ──────────────────────────\n\n"]
        if results:
            for i, (score, path) in enumerate(results, 1):
                tag = "✓ GREAT" if score >= 85 else ("~ GOOD " if score >= 70 else "? MAYBE")
                lines.append(f"  {i:2}. [{tag}] {score}%  {os.path.basename(path)}\n")
                lines.append(f"       📁 {os.path.dirname(path)}\n\n")
            lines.append(f"  Found {len(results)} results in {elapsed:.2f}s\n")
        else:
            lines.append(f"  No matches found ({elapsed:.2f}s).\n  Try fewer or different keywords.\n")
        self.app.after(0, lambda: write_textbox(self.file_out, "".join(lines)))

# ══════════════════════════════════════════════════════════════════════════
# HARDWARE PANEL
# ══════════════════════════════════════════════════════════════════════════
class HardwarePanel(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color=DARK_BG, corner_radius=0)
        self.app = app
        
        self.grid_columnconfigure(0, weight=3)
        self.grid_columnconfigure(1, weight=2)
        self.grid_rowconfigure(1, weight=1)

        hdr = ctk.CTkFrame(self, fg_color=PANEL_BG, corner_radius=12, height=64)
        hdr.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0,12))
        hdr.grid_propagate(False)
        ctk.CTkLabel(hdr, text="🖥  Hardware Info & Live Graphs",
                     font=ctk.CTkFont("Segoe UI", 18, "bold"),
                     text_color=TEXT_PRIMARY).pack(side="left", padx=20, pady=16)
        
        self.live_hw_active = True
        self.live_btn = ctk.CTkButton(hdr, text="Pause Graphs", width=110, height=36,
                                      fg_color=ACCENT2, hover_color=ACCENT,
                                      font=ctk.CTkFont("Segoe UI", 12), corner_radius=8,
                                      command=self._toggle_live_hw)
        self.live_btn.pack(side="right", padx=20, pady=12)

        self.hw_out = create_output_box(self)
        self.hw_out.grid(row=1, column=0, sticky="nsew", padx=(0, 6))

        charts_frame = ctk.CTkFrame(self, fg_color="transparent")
        charts_frame.grid(row=1, column=1, sticky="nsew", padx=(6, 0))
        charts_frame.grid_columnconfigure(0, weight=1)
        charts_frame.grid_rowconfigure(0, weight=1)
        charts_frame.grid_rowconfigure(1, weight=1)

        cpu_card = create_card(charts_frame, "CPU Usage (%)")
        cpu_card.grid(row=0, column=0, sticky="nsew", pady=(0, 6))
        self.cpu_chart = RealTimeChart(cpu_card, line_color="#7f77dd")
        self.cpu_chart.pack(fill="both", expand=True, padx=10, pady=(4, 10))

        ram_card = create_card(charts_frame, "RAM Usage (%)")
        ram_card.grid(row=1, column=0, sticky="nsew", pady=(6, 0))
        self.ram_chart = RealTimeChart(ram_card, line_color="#1d9e75")
        self.ram_chart.pack(fill="both", expand=True, padx=10, pady=(4, 10))

        self.app._run_bg(self._hw_refresh)
        self._schedule_live_hw()

    def _toggle_live_hw(self):
        self.live_hw_active = not self.live_hw_active
        self.live_btn.configure(text="Resume Graphs" if not self.live_hw_active else "Pause Graphs")

    def _schedule_live_hw(self):
        if hasattr(self.app, "_active_tab") and self.app._active_tab == "hardware" and self.live_hw_active:
            self.app._run_bg(self._hw_live_tick)
        self.after(1000, self._schedule_live_hw)

    def _hw_live_tick(self):
        try:
            cpu = psutil.cpu_percent(interval=None)
            ram = psutil.virtual_memory().percent
            self.app.after(0, lambda: self.cpu_chart.add_point(cpu))
            self.app.after(0, lambda: self.ram_chart.add_point(ram))
        except NameError:
            pass

    def _hw_refresh(self):
        self.app.after(0, lambda: write_textbox(self.hw_out, "Reading hardware...\n"))
        info = backend.get_hardware_info()
        procs = backend.get_top_processes(12)
        lines = ["── System Info ──────────────────────────────────────────\n\n"]
        for k, v in info.items():
            lines.append(f"  {k:<18} {v}\n")
        lines.append("\n── Top Processes (by CPU) ───────────────────────────────\n\n")
        lines.append(f"  {'PID':<8} {'Name':<28} {'CPU%':>6}  {'RAM':>10}\n")
        lines.append("  " + "─" * 58 + "\n")
        for p in procs:
            mem = (p.get("memory_info") or type("", (), {"rss": 0})()).rss
            lines.append(f"  {p['pid']:<8} {p['name']:<28} "
                         f"{p.get('cpu_percent',0) or 0:>5.1f}%  {backend.human(mem):>10}\n")
        self.app.after(0, lambda: write_textbox(self.hw_out, "".join(lines)))

# ══════════════════════════════════════════════════════════════════════════
# INSTALLER PANEL
# ══════════════════════════════════════════════════════════════════════════
class InstallerPanel(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color=DARK_BG, corner_radius=0)
        self.app = app
        
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        hdr = ctk.CTkFrame(self, fg_color=PANEL_BG, corner_radius=12, height=64)
        hdr.grid(row=0, column=0, sticky="ew", pady=(0,12))
        hdr.grid_propagate(False)
        ctk.CTkLabel(hdr, text="📦  Software Installer",
                     font=ctk.CTkFont("Segoe UI", 18, "bold"),
                     text_color=TEXT_PRIMARY).pack(side="left", padx=20, pady=16)

        inp_row = ctk.CTkFrame(self, fg_color=DARK_BG)
        inp_row.grid(row=1, column=0, sticky="ew", pady=(0,12))
        inp_row.grid_columnconfigure(1, weight=1)

        self.action_var = ctk.StringVar(value="install")
        for i, (val, label) in enumerate([("install","Install"), ("uninstall","Uninstall")]):
            ctk.CTkRadioButton(inp_row, text=label, variable=self.action_var, value=val,
                               fg_color=ACCENT, font=ctk.CTkFont("Segoe UI", 13)).grid(row=0, column=i, padx=10)
        self.pkg_entry = ctk.CTkEntry(
            inp_row, placeholder_text="package name(s) — e.g.  ffmpeg vlc git",
            height=46, font=ctk.CTkFont("Segoe UI", 13),
            fg_color=PANEL_BG, border_color=ACCENT2, corner_radius=10)
        self.pkg_entry.grid(row=0, column=2, sticky="ew", padx=10)
        self.pkg_entry.bind("<Return>", lambda e: self.app._run_bg(self._do_install))

        ctk.CTkButton(inp_row, text="Go  ➤", width=90, height=46,
                      fg_color=ACCENT2, hover_color=ACCENT,
                      font=ctk.CTkFont("Segoe UI", 13, "bold"),
                      corner_radius=10,
                      command=lambda: self.app._run_bg(self._do_install)).grid(row=0, column=3)

        self.install_out = create_output_box(self)
        self.install_out.grid(row=2, column=0, sticky="nsew")
        pm = backend.detect_pm()
        write_textbox(self.install_out,
                      f"Package manager detected: {pm or 'none found'}\n\n"
                      "Enter package name(s) above and click Go.\n"
                      "Multiple packages: separate with spaces.\n")

    def _do_install(self):
        pkgs_raw = self.pkg_entry.get().strip()
        if not pkgs_raw:
            return
        action = self.action_var.get()
        pkgs = pkgs_raw.split()
        pm = backend.detect_pm()
        lines = [f"── {action.title()} — {pm or 'no pm'} ──────────────────────────\n\n"]
        self.app.after(0, lambda: write_textbox(self.install_out, "".join(lines)))
        for pkg in pkgs:
            already = shutil.which(pkg) is not None
            if action == "install" and already:
                where = shutil.which(pkg)
                lines.append(f"  ✓ {pkg} already installed ({where})\n")
            elif action == "uninstall" and not already:
                lines.append(f"  – {pkg} not found\n")
            else:
                if action == "uninstall":
                    confirmed = self.app._confirm(
                        "Confirm Uninstall",
                        f"Are you sure you want to uninstall '{pkg}'?\n\nThis will remove it from your system."
                    )
                    if not confirmed:
                        lines.append(f"  – Skipped: {pkg} (cancelled)\n")
                        self.app.after(0, lambda l="".join(lines): write_textbox(self.install_out, l))
                        continue
                cmd = (backend.PM_UNINSTALL if action == "uninstall" else backend.PM_INSTALL)[pm].format(p=pkg)
                lines.append(f"  → {cmd}\n")
                self.app.after(0, lambda l="".join(lines): write_textbox(self.install_out, l))
                ok, _, out = backend.run_install(pkg, pm, action == "uninstall")
                lines.append(f"  {'✓' if ok else '✗'} {pkg} {'done' if ok else 'FAILED'}\n")
                if not ok:
                    lines.append(f"    {out[:300]}\n")
            lines.append("\n")
            self.app.after(0, lambda l="".join(lines): write_textbox(self.install_out, l))

# ══════════════════════════════════════════════════════════════════════════
# PROCESS PANEL
# ══════════════════════════════════════════════════════════════════════════
class ProcessPanel(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color=DARK_BG, corner_radius=0)
        self.app = app
        
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        hdr = ctk.CTkFrame(self, fg_color=PANEL_BG, corner_radius=12, height=64)
        hdr.grid(row=0, column=0, sticky="ew", pady=(0,12))
        hdr.grid_propagate(False)
        ctk.CTkLabel(hdr, text="⚡  Processes",
                     font=ctk.CTkFont("Segoe UI", 18, "bold"),
                     text_color=TEXT_PRIMARY).pack(side="left", padx=20, pady=16)

        btn_row = ctk.CTkFrame(hdr, fg_color="transparent")
        btn_row.pack(side="right", padx=20, pady=10)
        ctk.CTkButton(btn_row, text="Refresh", width=100, height=36,
                      fg_color=ACCENT2, hover_color=ACCENT, corner_radius=8,
                      font=ctk.CTkFont("Segoe UI", 12),
                      command=lambda: self.app._run_bg(self._proc_refresh)).pack(side="left", padx=4)

        kill_row = ctk.CTkFrame(self, fg_color=DARK_BG)
        kill_row.grid(row=1, column=0, sticky="ew", pady=(0,12))
        kill_row.grid_columnconfigure(0, weight=1)
        self.kill_entry = ctk.CTkEntry(kill_row,
                                        placeholder_text="Enter process name or PID to stop — e.g.  chrome  or  18184",
                                        height=42, font=ctk.CTkFont("Segoe UI", 13),
                                        fg_color=PANEL_BG, border_color=RED_COL, corner_radius=10)
        self.kill_entry.grid(row=0, column=0, sticky="ew", padx=(0,10))
        ctk.CTkButton(kill_row, text="Kill  ✕", width=100, height=42,
                      fg_color=RED_COL, hover_color="#c03838",
                      font=ctk.CTkFont("Segoe UI", 12, "bold"),
                      corner_radius=10,
                      command=lambda: self.app._run_bg(self._kill_proc)).grid(row=0, column=1)

        self.proc_out = create_output_box(self)
        self.proc_out.grid(row=2, column=0, sticky="nsew")
        self.app._run_bg(self._proc_refresh)

    def _proc_refresh(self):
        self.app.after(0, lambda: write_textbox(self.proc_out, "Reading processes...\n"))
        procs = backend.get_top_processes(20)
        lines = [f"  {'PID':<8} {'Name':<28} {'Status':<12} {'CPU%':>6}  {'RAM':>10}\n",
                 "  " + "─" * 68 + "\n"]
        for p in procs:
            mem = (p.get("memory_info") or type("", (), {"rss": 0})()).rss
            lines.append(f"  {p['pid']:<8} {p['name']:<28} {p.get('status','?'):<12} "
                         f"{p.get('cpu_percent',0) or 0:>5.1f}%  {backend.human(mem):>10}\n")
        self.app.after(0, lambda: write_textbox(self.proc_out, "".join(lines)))

    def _kill_proc(self):
        input_val = self.kill_entry.get().strip()
        if not input_val:
            return
            
        try:
            is_pid = input_val.isdigit()
            pid_to_kill = int(input_val) if is_pid else None
            
            killed = []
            for p in psutil.process_iter(["pid", "name"]):
                try:
                    if is_pid:
                        if p.info["pid"] == pid_to_kill:
                            p.kill()
                            killed.append(f"{p.info['name']} (PID {p.info['pid']})")
                            break
                    else:
                        if input_val.lower() in p.info["name"].lower():
                            p.kill()
                            killed.append(f"{p.info['name']} (PID {p.info['pid']})")
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
            
            if killed:
                msg = "Successfully stopped:\n" + "".join(f"  ✓ {k}\n" for k in killed)
            else:
                msg = f"No process matching '{input_val}' found.\n"
        except NameError:
            msg = "⚠️ psutil library is not available. Cannot stop processes.\n"

        self.app.after(0, lambda: write_textbox(self.proc_out, msg))
        self.app.after(800, lambda: self.app._run_bg(self._proc_refresh))

# ══════════════════════════════════════════════════════════════════════════
# DIAGNOSTICS PANEL
# ══════════════════════════════════════════════════════════════════════════
class DiagnosticsPanel(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color=DARK_BG, corner_radius=0)
        self.app = app
        
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # Header
        hdr = ctk.CTkFrame(self, fg_color=PANEL_BG, corner_radius=12, height=64)
        hdr.grid(row=0, column=0, sticky="ew", pady=(0,12))
        hdr.grid_propagate(False)
        ctk.CTkLabel(hdr, text="🔧  Proactive Diagnostics & Self-Healing",
                     font=ctk.CTkFont("Segoe UI", 18, "bold"),
                     text_color=TEXT_PRIMARY).pack(side="left", padx=20, pady=16)

        btn_row = ctk.CTkFrame(hdr, fg_color="transparent")
        btn_row.pack(side="right", padx=20, pady=10)
        ctk.CTkButton(btn_row, text="Run Diagnostics", width=130, height=36,
                      fg_color=ACCENT2, hover_color=ACCENT,
                      font=ctk.CTkFont("Segoe UI", 12, "bold"),
                      corner_radius=8,
                      command=lambda: self.app._run_bg(self._run_diagnostics_action)).pack(side="left", padx=4)

        # Output box for results
        self.diag_out = create_output_box(self)
        self.diag_out.grid(row=1, column=0, sticky="nsew", pady=(0, 12))

        # Dynamic healing buttons frame
        self.heal_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.heal_frame.grid(row=2, column=0, sticky="ew", pady=(4, 0))
        self.heal_frame.grid_columnconfigure(0, weight=1)

        write_textbox(self.diag_out,
                      "Click the 'Run Diagnostics' button above to perform a full system scan.\n\n"
                      "We will check:\n"
                      "  • Network & DNS resolve capacity\n"
                      "  • System RAM utilization & top memory consumer processes\n"
                      "  • Disk space capacity limits\n\n"
                      "If issues are found, self-healing options will appear here to resolve them automatically.")

    def _run_diagnostics_action(self):
        self.app.after(0, lambda: write_textbox(self.diag_out, "Running full system diagnostics...\n"))
        self.app.after(0, self._clear_heal_frame)
        
        diag = backend.run_diagnostics()
        
        lines = ["🔧 System Diagnostics Report\n"]
        lines.append("=" * 45 + "\n\n")
        
        # 1. DNS Status
        dns = diag["dns"]
        if dns["ok"]:
            lines.append(f"🟢 [Network & DNS]: {dns['msg']}\n\n")
        else:
            lines.append(f"🔴 [Network & DNS]: {dns['msg']}\n")
            lines.append("   Action: Clean & flush DNS configuration.\n\n")

        # 2. RAM Status
        ram = diag["ram"]
        if ram["ok"]:
            lines.append(f"🟢 [Memory / RAM]: {ram['msg']}\n\n")
        else:
            lines.append(f"🔴 [Memory / RAM]: {ram['msg']}\n")
            if ram.get("hog"):
                hog = ram["hog"]
                hog_size_human = backend.human(ram.get("hog_size", 0))
                lines.append(f"   Memory Hog: {hog['name']} (PID: {hog['pid']}) using {hog_size_human}\n")
                lines.append("   Action: Close memory-hogging application.\n\n")

        # 3. Disk Status
        disk = diag["disk"]
        if disk["ok"]:
            lines.append(f"🟢 [Disk Storage]: {disk['msg']}\n\n")
        else:
            lines.append(f"🔴 [Disk Storage]: {disk['msg']}\n")
            lines.append("   Action: Run Quick Disk Clean from the 'Disk & Space' tab.\n\n")
            
        # Summary
        if dns["ok"] and ram["ok"] and disk["ok"]:
            lines.append("🎉 All systems nominal! No issues detected.")
        else:
            lines.append("⚠️ Potential optimization or repair issues identified. Click the buttons below to Self-Heal.")

        self.app.after(0, lambda: write_textbox(self.diag_out, "".join(lines)))
        self.app.after(0, lambda: self._show_healing_buttons(diag))

    def _clear_heal_frame(self):
        for widget in self.heal_frame.winfo_children():
            widget.destroy()

    def _show_healing_buttons(self, diag):
        self._clear_heal_frame()
        
        dns = diag["dns"]
        ram = diag["ram"]
        disk = diag["disk"]
        
        row_idx = 0
        
        if not dns["ok"]:
            f = ctk.CTkFrame(self.heal_frame, fg_color=PANEL_BG, corner_radius=8)
            f.grid(row=row_idx, column=0, sticky="ew", pady=4)
            f.grid_columnconfigure(0, weight=1)
            
            ctk.CTkLabel(f, text="⚠️ DNS / Network issue detected. Let SysBuddy rebuild the DNS cache.",
                         font=LABEL_FONT, text_color=TEXT_PRIMARY).grid(row=0, column=0, padx=16, pady=8, sticky="w")
            
            ctk.CTkButton(f, text="🔧 Repair DNS (Flush Cache)", fg_color=ACCENT2, hover_color=ACCENT,
                          font=SANS_BOLD, command=lambda: self.app._run_bg(self._heal_dns_action)).grid(row=0, column=1, padx=16, pady=8)
            row_idx += 1
            
        if not ram["ok"] and ram.get("hog"):
            hog = ram["hog"]
            f = ctk.CTkFrame(self.heal_frame, fg_color=PANEL_BG, corner_radius=8)
            f.grid(row=row_idx, column=0, sticky="ew", pady=4)
            f.grid_columnconfigure(0, weight=1)
            
            hog_size_human = backend.human(ram.get("hog_size", 0))
            ctk.CTkLabel(f, text=f"⚠️ High RAM: '{hog['name']}' (PID: {hog['pid']}) is consuming {hog_size_human}.",
                         font=LABEL_FONT, text_color=TEXT_PRIMARY).grid(row=0, column=0, padx=16, pady=8, sticky="w")
            
            ctk.CTkButton(f, text=f"✕ Stop Process", fg_color=RED_COL, hover_color="#c03838",
                          font=SANS_BOLD, command=lambda: self.app._run_bg(self._kill_ram_hog_action, hog["pid"], hog["name"])).grid(row=0, column=1, padx=16, pady=8)
            row_idx += 1

        if not disk["ok"]:
            f = ctk.CTkFrame(self.heal_frame, fg_color=PANEL_BG, corner_radius=8)
            f.grid(row=row_idx, column=0, sticky="ew", pady=4)
            f.grid_columnconfigure(0, weight=1)
            
            ctk.CTkLabel(f, text="⚠️ Low disk storage. Scan for large unused files or system caches.",
                         font=LABEL_FONT, text_color=TEXT_PRIMARY).grid(row=0, column=0, padx=16, pady=8, sticky="w")
            
            ctk.CTkButton(f, text="💾 Open Disk Clean", fg_color=ACCENT2, hover_color=ACCENT,
                          font=SANS_BOLD, command=lambda: self.app.switch_tab("disk")).grid(row=0, column=1, padx=16, pady=8)
            row_idx += 1

    def _heal_dns_action(self):
        self.app.after(0, lambda: append_textbox(self.diag_out, "\n🔧 Executing DNS self-heal commands...\n"))
        ok, msg = backend.self_heal_dns()
        if ok:
            self.app.after(0, lambda: append_textbox(self.diag_out, f"🟢 Success: {msg}\n"))
        else:
            self.app.after(0, lambda: append_textbox(self.diag_out, f"🔴 Error: {msg}\n"))
        self.app.after(1500, lambda: self.app._run_bg(self._run_diagnostics_action))

    def _kill_ram_hog_action(self, pid, name):
        confirmed = self.app._confirm(
            "Confirm Close Process",
            f"Are you sure you want to stop the memory hogging process?\n\n{name} (PID: {pid})\n\nThis will terminate the application."
        )
        if not confirmed:
            return
            
        self.app.after(0, lambda: append_textbox(self.diag_out, f"\n✕ Terminating process {name} (PID: {pid})...\n"))
        try:
            p = psutil.Process(pid)
            p.kill()
            self.app.after(0, lambda: append_textbox(self.diag_out, f"🟢 Process {name} was successfully stopped.\n"))
        except Exception as e:
            self.app.after(0, lambda: append_textbox(self.diag_out, f"🔴 Error stopping process: {str(e)}\n"))
        self.app.after(1500, lambda: self.app._run_bg(self._run_diagnostics_action))

# ══════════════════════════════════════════════════════════════════════════
# SETTINGS PANEL
# ══════════════════════════════════════════════════════════════════════════
class SettingsPanel(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color=DARK_BG, corner_radius=0)
        self.app = app
        
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Header
        hdr = ctk.CTkFrame(self, fg_color=PANEL_BG, corner_radius=12, height=64)
        hdr.grid(row=0, column=0, sticky="ew", pady=(0,12))
        hdr.grid_propagate(False)
        ctk.CTkLabel(hdr, text="⚙️  Settings",
                     font=ctk.CTkFont("Segoe UI", 18, "bold"),
                     text_color=TEXT_PRIMARY).pack(side="left", padx=20, pady=16)

        # Scrollable container for settings options
        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        scroll.grid(row=1, column=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)

        # LLM Settings Card
        llm_card = create_card(scroll, "LLM Configuration")
        llm_card.pack(fill="x", pady=(0, 12))
        
        # Nested grid container to avoid mix of pack and grid inside the card
        llm_grid = ctk.CTkFrame(llm_card, fg_color="transparent")
        llm_grid.pack(fill="x", padx=16, pady=8)
        llm_grid.grid_columnconfigure(1, weight=1)
        
        # Mode Selection
        ctk.CTkLabel(llm_grid, text="AI Mode:", font=LABEL_FONT, text_color=TEXT_PRIMARY).grid(row=0, column=0, padx=0, pady=8, sticky="w")
        
        self.mode_var = ctk.StringVar(value=self.app.config.get("mode", "local"))
        mode_options = {
            "local": "Local Keywords (No API required)",
            "groq_user": "Groq API (Use my API Key)",
            "groq_dev": "Groq API (Use developer API Key)",
            "ollama": "Local Ollama"
        }
        
        self.mode_menu = ctk.CTkComboBox(
            llm_grid,
            values=list(mode_options.values()),
            font=SANS_FONT,
            dropdown_font=SANS_FONT,
            width=300,
            command=self._on_mode_change
        )
        curr_mode = self.app.config.get("mode", "local")
        curr_display = mode_options.get(curr_mode, "Local Keywords (No API required)")
        self.mode_menu.set(curr_display)
        self.mode_menu.grid(row=0, column=1, padx=16, pady=8, sticky="w")

        # Groq API Key Entry
        ctk.CTkLabel(llm_grid, text="Groq API Key:", font=LABEL_FONT, text_color=TEXT_PRIMARY).grid(row=1, column=0, padx=0, pady=8, sticky="w")
        self.groq_entry = ctk.CTkEntry(
            llm_grid,
            placeholder_text="gsk_...",
            width=400,
            font=SANS_FONT,
            show="*"
        )
        self.groq_entry.insert(0, self.app.config.get("groq_key", ""))
        self.groq_entry.grid(row=1, column=1, padx=16, pady=8, sticky="w")

        # Ollama API URL
        ctk.CTkLabel(llm_grid, text="Ollama URL:", font=LABEL_FONT, text_color=TEXT_PRIMARY).grid(row=2, column=0, padx=0, pady=8, sticky="w")
        self.ollama_url_entry = ctk.CTkEntry(
            llm_grid,
            placeholder_text="http://localhost:11434",
            width=300,
            font=SANS_FONT
        )
        self.ollama_url_entry.insert(0, self.app.config.get("ollama_url", "http://localhost:11434"))
        self.ollama_url_entry.grid(row=2, column=1, padx=16, pady=8, sticky="w")

        # Ollama Model Name
        ctk.CTkLabel(llm_grid, text="Ollama Model:", font=LABEL_FONT, text_color=TEXT_PRIMARY).grid(row=3, column=0, padx=0, pady=8, sticky="w")
        self.ollama_model_entry = ctk.CTkEntry(
            llm_grid,
            placeholder_text="llama3",
            width=200,
            font=SANS_FONT
        )
        self.ollama_model_entry.insert(0, self.app.config.get("ollama_model", "llama3"))
        self.ollama_model_entry.grid(row=3, column=1, padx=16, pady=8, sticky="w")

        # Developer Key Obfuscator Card
        dev_card = create_card(scroll, "Developer API Key Obfuscator Tool")
        dev_card.pack(fill="x", pady=(0, 12))
        
        # Nested grid container to avoid mix of pack and grid inside the card
        dev_grid = ctk.CTkFrame(dev_card, fg_color="transparent")
        dev_grid.pack(fill="x", padx=16, pady=8)
        dev_grid.grid_columnconfigure(1, weight=1)
        
        ctk.CTkLabel(dev_grid, text="Raw API Key:", font=LABEL_FONT, text_color=TEXT_PRIMARY).grid(row=0, column=0, padx=0, pady=8, sticky="w")
        self.raw_key_entry = ctk.CTkEntry(
            dev_grid,
            placeholder_text="Paste raw Groq API Key here to obfuscate",
            width=400,
            font=SANS_FONT
        )
        self.raw_key_entry.grid(row=0, column=1, padx=16, pady=8, sticky="w")

        ctk.CTkLabel(dev_grid, text="Obfuscated String:", font=LABEL_FONT, text_color=TEXT_PRIMARY).grid(row=1, column=0, padx=0, pady=8, sticky="w")
        self.obfuscated_entry = ctk.CTkEntry(
            dev_grid,
            placeholder_text="Click 'Obfuscate' to generate key string",
            width=400,
            font=SANS_FONT
        )
        self.obfuscated_entry.grid(row=1, column=1, padx=16, pady=8, sticky="w")

        btn_dev_row = ctk.CTkFrame(dev_grid, fg_color="transparent")
        btn_dev_row.grid(row=2, column=1, padx=16, pady=8, sticky="w")
        
        ctk.CTkButton(
            btn_dev_row,
            text="Obfuscate Key",
            width=140,
            height=32,
            fg_color=ACCENT2,
            hover_color=ACCENT,
            font=SANS_BOLD,
            command=self._generate_obfuscated_string
        ).pack(side="left")

        # Save Button & Success Label
        save_frame = ctk.CTkFrame(scroll, fg_color="transparent")
        save_frame.pack(fill="x", pady=12)
        
        self.save_status_label = ctk.CTkLabel(save_frame, text="", font=LABEL_FONT, text_color=GREEN)
        self.save_status_label.pack(side="left", padx=16)

        ctk.CTkButton(
            save_frame,
            text="Save Settings",
            width=160,
            height=40,
            fg_color=ACCENT2,
            hover_color=ACCENT,
            font=SANS_BOLD,
            command=self._save_settings_action
        ).pack(side="right", padx=16)

        # Trigger initial UI updates for enabled/disabled settings fields
        self._on_mode_change(curr_display)

    def _on_mode_change(self, display_val: str):
        if "Local Keywords" in display_val:
            self.groq_entry.configure(state="disabled", fg_color="#2b2b36")
            self.ollama_url_entry.configure(state="disabled", fg_color="#2b2b36")
            self.ollama_model_entry.configure(state="disabled", fg_color="#2b2b36")
        elif "Groq API (Use my API Key)" in display_val:
            self.groq_entry.configure(state="normal", fg_color=PANEL_BG)
            self.ollama_url_entry.configure(state="disabled", fg_color="#2b2b36")
            self.ollama_model_entry.configure(state="disabled", fg_color="#2b2b36")
        elif "Groq API (Use developer API Key)" in display_val:
            self.groq_entry.configure(state="disabled", fg_color="#2b2b36")
            self.ollama_url_entry.configure(state="disabled", fg_color="#2b2b36")
            self.ollama_model_entry.configure(state="disabled", fg_color="#2b2b36")
        elif "Local Ollama" in display_val:
            self.groq_entry.configure(state="disabled", fg_color="#2b2b36")
            self.ollama_url_entry.configure(state="normal", fg_color=PANEL_BG)
            self.ollama_model_entry.configure(state="normal", fg_color=PANEL_BG)

    def _save_settings_action(self):
        display_val = self.mode_menu.get()
        mode_map = {
            "Local Keywords (No API required)": "local",
            "Groq API (Use my API Key)": "groq_user",
            "Groq API (Use developer API Key)": "groq_dev",
            "Local Ollama": "ollama"
        }
        self.app.config["mode"] = mode_map.get(display_val, "local")
        self.app.config["groq_key"] = self.groq_entry.get().strip()
        self.app.config["ollama_url"] = self.ollama_url_entry.get().strip()
        self.app.config["ollama_model"] = self.ollama_model_entry.get().strip()
        
        config.save_config(self.app.config)
        
        self.save_status_label.configure(text="✓ Settings saved successfully!")
        self.after(3000, lambda: self.save_status_label.configure(text=""))

    def _generate_obfuscated_string(self):
        raw_key = self.raw_key_entry.get().strip()
        if not raw_key:
            return
        obf = config.obfuscate_key(raw_key)
        self.obfuscated_entry.delete(0, "end")
        self.obfuscated_entry.insert(0, obf)
