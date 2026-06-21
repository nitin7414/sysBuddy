import os
import sys
import shutil
import subprocess
import platform
import re
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional

# ── optional deps ──────────────────────────────────────────────────────────────
try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False

try:
    from thefuzz import fuzz
    HAS_FUZZ = True
except ImportError:
    HAS_FUZZ = False

# ── constants ──────────────────────────────────────────────────────────────────
STOP_WORDS = {"a","an","the","is","in","on","at","to","for","of","and","or",
              "that","this","it","my","me","i","can","you","please","help",
              "some","what","which","where","how","show","tell","give"}

INTENT_KEYWORDS = {
    "disk":     ["disk","space","storage","free","usage","clean","size","full",
                 "gb","mb","drive","cleanup","junk","large","biggest"],
    "file":     ["find","search","locate","where","file","folder","document",
                 "lost","missing","forgot","named","called","look"],
    "hardware": ["hardware","cpu","ram","memory","gpu","processor","temperature",
                 "temp","battery","network","wifi","spec","check","info",
                 "system","performance","speed"],
    "install":  ["install","setup","add","get","download","package","software",
                 "app","program","uninstall","remove","update","upgrade","version"],
    "process":  ["process","running","kill","stop","pid","usage","top","task"],
}

IGNORE_DIRS = {
    "appdata", "local settings", "application data", "cookies", "nethood",
    "printhood", "recent", "sendto", "start menu", "templates", "node_modules",
    ".git", ".venv", "venv", ".conda", ".cargo", ".rustup", ".dotnet", ".nuget",
    ".cache", "sysbuddy_deleted", "library"
}

FILE_SEARCH_SKIP_WORDS = {
    "find", "search", "locate", "where", "look", "looking", "called", "named",
    "file", "folder", "directory", "files", "folders", "directories", "path", "paths",
    "document", "documents", "name", "names", "filename", "filenames", "with", "having",
    "type", "format", "extension", "ext", "show", "get", "display", "retrieve",
    "fetch", "open", "view", "check", "scan", "read", "list", "grab", "please", "me",
    "sysbuddy", "assistant", "buddy", "about", "under", "inside", "within", "kind", "sort"
}

SAFE_CLEAN = [Path.home()/".cache", Path("/tmp"), Path("/var/tmp")]

PM_INSTALL   = {"apt":"sudo apt install -y {p}","apt-get":"sudo apt-get install -y {p}",
                "dnf":"sudo dnf install -y {p}","yum":"sudo yum install -y {p}",
                "pacman":"sudo pacman -S --noconfirm {p}","brew":"brew install {p}",
                "zypper":"sudo zypper install -y {p}"}
PM_UNINSTALL = {"apt":"sudo apt remove -y {p}","apt-get":"sudo apt-get remove -y {p}",
                "dnf":"sudo dnf remove -y {p}","yum":"sudo yum remove -y {p}",
                "pacman":"sudo pacman -R {p}","brew":"brew uninstall {p}",
                "zypper":"sudo zypper remove {p}"}

# ── helper functions ──────────────────────────────────────────────────────────
def is_hidden_or_system(path_or_entry) -> bool:
    name = getattr(path_or_entry, "name", None)
    if name is None:
        name = os.path.basename(str(path_or_entry))
    if name.startswith('.'):
        return True
    if name.lower() in IGNORE_DIRS:
        return True
    
    if platform.system() == "Windows":
        try:
            if hasattr(path_or_entry, "stat"):
                attrs = path_or_entry.stat(follow_symlinks=False).st_file_attributes
            else:
                attrs = os.stat(str(path_or_entry)).st_file_attributes
            if attrs & (2 | 4):  # 2: HIDDEN, 4: SYSTEM
                return True
        except Exception:
            pass
    return False

def human(n: float) -> str:
    for unit in ("B","KB","MB","GB","TB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} PB"

def detect_intent(query: str) -> str:
    q = query.lower()
    words_in_query = set(re.findall(r'\b\w+\b', q))
    
    scores = {}
    for intent, keywords in INTENT_KEYWORDS.items():
        score = 0.0
        for kw in keywords:
            if kw in words_in_query:
                if kw in {"find", "search", "locate", "where", "look", "looking", "called", "named"}:
                    score += 0.5
                else:
                    score += 1.5
            else:
                matched = False
                for w in words_in_query:
                    if w.startswith(kw) or (len(kw) > 3 and kw in w):
                        matched = True
                        break
                if matched:
                    if kw in {"find", "search", "locate", "where", "look", "looking", "called", "named"}:
                        score += 0.3
                    else:
                        score += 1.2
        scores[intent] = score

    best = max(scores, key=scores.get)
    return best if scores[best] >= 0.5 else "unknown"

def extract_keywords(query: str) -> list:
    tokens = re.findall(r'\b\w+\b', query.lower())
    return [t for t in tokens if t not in STOP_WORDS and len(t) > 2]

# ── disk scanner ──────────────────────────────────────────────────────────────
def get_disk_info() -> list:
    rows = []
    if HAS_PSUTIL:
        for part in psutil.disk_partitions(all=False):
            try:
                u = psutil.disk_usage(part.mountpoint)
                rows.append({"mount": part.mountpoint,
                             "total": u.total, "used": u.used,
                             "free": u.free, "pct": u.percent})
            except (PermissionError, OSError):
                pass
    else:
        t, u, f = shutil.disk_usage("/")
        rows.append({"mount": "/", "total": t, "used": u,
                     "free": f, "pct": u/t*100})
    return rows

def find_large_dirs(root: str, top: int = 8, workers: int = 12) -> list:
    def dir_size(path):
        total = 0
        try:
            for e in os.scandir(path):
                try:
                    if e.is_file(follow_symlinks=False):
                        total += e.stat(follow_symlinks=False).st_size
                    elif e.is_dir(follow_symlinks=False):
                        if is_hidden_or_system(e):
                            continue
                        total += dir_size(e.path)
                except (PermissionError, OSError):
                    pass
        except (PermissionError, OSError):
            pass
        return total
    try:
        children = []
        for entry in os.scandir(root):
            try:
                if entry.is_dir(follow_symlinks=False):
                    if is_hidden_or_system(entry):
                        continue
                    children.append(entry.path)
            except (PermissionError, OSError):
                pass
    except (PermissionError, OSError):
        return []
    sizes = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futures = {ex.submit(dir_size, p): p for p in children}
        for fut in as_completed(futures):
            sizes.append((fut.result(), futures[fut]))
    sizes.sort(reverse=True)
    return sizes[:top]

def get_folder_last_used_days(path: str) -> int:
    try:
        st = os.stat(path)
        mtime = st.st_mtime
        for entry in os.scandir(path):
            try:
                if entry.is_file(follow_symlinks=False):
                    mtime = max(mtime, entry.stat(follow_symlinks=False).st_mtime)
            except Exception:
                pass
        return max(0, int((time.time() - mtime) / 86400))
    except Exception:
        return 0

def get_large_unused_files(min_size_mb: int = 50, min_days: int = 14) -> list:
    roots = [
        str(Path.home() / "Downloads"),
        str(Path.home() / "Documents"),
        str(Path.home() / "Desktop")
    ]
    min_size_bytes = min_size_mb * 1024 * 1024
    now = time.time()
    results = []
    for r in roots:
        p = Path(r)
        if not p.exists():
            continue
        try:
            for entry in os.scandir(r):
                try:
                    if entry.is_file(follow_symlinks=False):
                        if is_hidden_or_system(entry):
                            continue
                        st = entry.stat(follow_symlinks=False)
                        if st.st_size >= min_size_bytes:
                            last_used = max(st.st_atime, st.st_mtime)
                            days_unused = max(0, int((now - last_used) / 86400))
                            if days_unused >= min_days:
                                results.append({
                                    "path": entry.path,
                                    "name": entry.name,
                                    "size": st.st_size,
                                    "days": days_unused,
                                    "folder": r
                                })
                except Exception:
                    pass
        except Exception:
            pass
    return sorted(results, key=lambda x: x["size"], reverse=True)

def get_cleanable() -> list:
    def get_dir_size(path):
        total = 0
        try:
            for e in os.scandir(path):
                try:
                    if e.is_file(follow_symlinks=False):
                        total += e.stat(follow_symlinks=False).st_size
                    elif e.is_dir(follow_symlinks=False):
                        if is_hidden_or_system(e):
                            continue
                        total += get_dir_size(e.path)
                except (PermissionError, OSError):
                    pass
        except (PermissionError, OSError):
            pass
        return total

    rows = []
    for p in SAFE_CLEAN:
        try:
            if p.exists():
                size = get_dir_size(str(p))
                if size > 500_000:
                    rows.append((size, str(p)))
        except (PermissionError, OSError):
            pass
    return sorted(rows, reverse=True)

def move_to_trash(path: str) -> tuple:
    try:
        import send2trash
        send2trash.send2trash(path)
        return True, "moved to Trash"
    except ImportError:
        pass
    dst = path + ".sysbuddy_deleted"
    try:
        os.rename(path, dst)
        return True, f"renamed to {os.path.basename(dst)} (recoverable)"
    except Exception as e:
        return False, str(e)

# ── file searcher ─────────────────────────────────────────────────────────────
def search_files(keywords: list, roots: Optional[list] = None,
                  min_score: int = 52, max_results: int = 20,
                  workers: int = 16) -> list:
    if not keywords:
        return []
    if roots is None:
        roots = [str(Path.home())]

    def walk(root_path):
        found = []
        try:
            for e in os.scandir(root_path):
                try:
                    if e.is_file(follow_symlinks=False):
                        if is_hidden_or_system(e):
                            continue
                        found.append(e.path)
                    elif e.is_dir(follow_symlinks=False):
                        if is_hidden_or_system(e):
                            continue
                        found.extend(walk(e.path))
                except (PermissionError, OSError):
                    pass
        except (PermissionError, OSError):
            pass
        return found

    dirs_to_walk = []
    all_files = []
    for r in roots:
        try:
            for entry in os.scandir(r):
                try:
                    if entry.is_file(follow_symlinks=False):
                        if is_hidden_or_system(entry):
                            continue
                        all_files.append(entry.path)
                    elif entry.is_dir(follow_symlinks=False):
                        if is_hidden_or_system(entry):
                            continue
                        dirs_to_walk.append(entry.path)
                except (PermissionError, OSError):
                    pass
        except (PermissionError, OSError):
            pass

    if dirs_to_walk:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            for res in ex.map(walk, dirs_to_walk):
                all_files.extend(res)

    def score(path):
        name = os.path.basename(path).lower()
        if not any(any(c in name for c in k) for k in keywords):
            return (0, path)
        if HAS_FUZZ:
            s = int(sum(fuzz.partial_ratio(k, name) for k in keywords) / len(keywords))
        else:
            s = int(sum(100 if k in name else 0 for k in keywords) / len(keywords))
        return (s, path)

    results = []
    BATCH = 3000
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for i in range(0, len(all_files), BATCH):
            for s, path in ex.map(score, all_files[i:i+BATCH]):
                if s >= min_score:
                    results.append((s, path))

    results.sort(reverse=True)
    return results[:max_results]

# ── hardware & processes ───────────────────────────────────────────────────────
def get_hardware_info() -> dict:
    info = {
        "OS":      f"{platform.system()} {platform.release()}",
        "Machine": platform.machine(),
        "Node":    platform.node(),
        "CPU":     platform.processor() or platform.machine(),
    }
    if HAS_PSUTIL:
        freq  = psutil.cpu_freq()
        mem   = psutil.virtual_memory()
        swap  = psutil.swap_memory()
        net   = psutil.net_io_counters()
        info.update({
            "CPU Cores":  str(psutil.cpu_count(logical=True)),
            "CPU Usage":  f"{psutil.cpu_percent(interval=0.5):.1f}%",
            "CPU Freq":   f"{freq.current:.0f} MHz" if freq else "N/A",
            "RAM Total":  human(mem.total),
            "RAM Used":   f"{mem.percent:.0f}%  ({human(mem.used)})",
            "RAM Free":   human(mem.available),
            "Swap":       f"{human(swap.total)} ({swap.percent:.0f}% used)",
            "Net ↑ Sent": human(net.bytes_sent),
            "Net ↓ Recv": human(net.bytes_recv),
        })
        try:
            temps = psutil.sensors_temperatures()
            for sensor, readings in (temps or {}).items():
                for r in readings[:1]:
                    info[f"Temp ({sensor})"] = f"{r.current:.1f}°C"
        except Exception:
            pass
    return info

def get_top_processes(n: int = 10) -> list:
    if not HAS_PSUTIL:
        return []
    procs = []
    for p in psutil.process_iter(["pid","name","cpu_percent","memory_info","status"]):
        try:
            procs.append(p.info)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    procs.sort(key=lambda x: x.get("cpu_percent",0) or 0, reverse=True)
    return procs[:n]

# ── software installer ─────────────────────────────────────────────────────────
def detect_pm() -> Optional[str]:
    for pm in ("apt","apt-get","dnf","yum","pacman","brew","zypper"):
        if shutil.which(pm):
            return pm
    return None

def run_install(pkg: str, pm: str, uninstall: bool = False) -> tuple:
    cmd = (PM_UNINSTALL if uninstall else PM_INSTALL)[pm].format(p=pkg)
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=120)
        return r.returncode == 0, cmd, r.stdout + r.stderr
    except subprocess.TimeoutExpired:
        return False, cmd, "Timed out after 120s"

# ── diagnostics ────────────────────────────────────────────────────────────────
def run_diagnostics() -> dict:
    results = {
        "dns": {"ok": True, "msg": "Network and DNS are working properly."},
        "ram": {"ok": True, "msg": "Memory usage is normal.", "hog": None},
        "disk": {"ok": True, "msg": "Disk storage is sufficient."}
    }
    try:
        import socket
        socket.setdefaulttimeout(2)
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.connect(("8.8.8.8", 53))
        s.close()
        socket.gethostbyname("google.com")
    except Exception:
        results["dns"] = {
            "ok": False,
            "msg": "⚠️ Network/DNS issue detected! Unable to resolve web addresses."
        }
    if HAS_PSUTIL:
        mem = psutil.virtual_memory()
        if mem.percent > 85:
            top_hog = None
            max_rss = 0
            for p in psutil.process_iter(["pid", "name", "memory_info"]):
                try:
                    m_info = p.info.get("memory_info")
                    if m_info:
                        rss = m_info.rss
                        if rss > max_rss:
                            max_rss = rss
                            top_hog = p.info
                except (psutil.NoSuchProcess, psutil.AccessDenied, AttributeError):
                    pass
            results["ram"] = {
                "ok": False,
                "msg": f"⚠️ High memory usage ({mem.percent}%). System might feel slow.",
                "hog": top_hog,
                "hog_size": max_rss
            }
    disks = get_disk_info()
    for d in disks:
        if d["pct"] > 85:
            results["disk"] = {
                "ok": False,
                "msg": f"⚠️ Drive {d['mount']} is almost full ({d['pct']:.1f}% used)."
            }
            break
    return results

def self_heal_dns() -> tuple:
    if platform.system() == "Windows":
        try:
            subprocess.run("ipconfig /flushdns", shell=True, capture_output=True, text=True)
            subprocess.run("ipconfig /registerdns", shell=True, capture_output=True, text=True)
            return True, "DNS cache flushed and re-registered successfully."
        except Exception as e:
            return False, str(e)
    else:
        try:
            subprocess.run("sudo systemd-resolve --flush-caches", shell=True, capture_output=True, text=True)
            return True, "DNS cache flushed successfully (Linux)."
        except Exception:
            try:
                subprocess.run("sudo killall -HUP mDNSResponder", shell=True, capture_output=True, text=True)
                return True, "DNS cache flushed successfully (macOS)."
            except Exception as e:
                return False, f"Could not flush DNS: {str(e)}"
