"""Main application window — pure tk/ttk, no CTk widgets in hot resize path."""
from __future__ import annotations

import concurrent.futures as _futures
import threading
import tkinter as tk
import tkinter.ttk as ttk
from pathlib import Path
from tkinter import filedialog, messagebox

from PIL import ImageTk

from importmedia.core.importer import ImportWorker, Operation, delete_files
from importmedia.core.scanner import FileEntry, scan, mtp_scan, _is_mtp_path
from importmedia.core.settings import Settings
from importmedia.utils.thumbnail_utils import make_preview, make_thumbnail

_THUMB_EXECUTOR = _futures.ThreadPoolExecutor(max_workers=4, thread_name_prefix="thumb")

THUMB_SIZE  = (96, 96)
_ROW_HEIGHT = THUMB_SIZE[1] + 8

_COL_HEADERS = ("", "",              "Source File", "Destination", "Type", "Date", "Size")
_COL_WIDTHS  = (34, THUMB_SIZE[0]+8, 220,           250,           55,     90,     65)
_COL_STRETCH = (False, False,        True,           True,          False,  False,  False)
_NCOLS       = len(_COL_HEADERS)

# Dark palette
_D_BG        = "#1e1e1e"
_D_SURFACE   = "#2b2b2b"
_D_HEADER    = "#3a3a3a"
_D_BORDER    = "#444444"
_D_FG        = "#eeeeee"
_D_FG_DIM    = "#999999"
_D_ACCENT    = "#1f6fbf"
_D_ACCENT_H  = "#2980d9"
_D_BTN_RED   = "#a93226"
_D_BTN_RED_H = "#c0392b"

# Light palette
_L_BG        = "#f0f0f0"
_L_SURFACE   = "#e0e0e0"
_L_HEADER    = "#c8c8c8"
_L_BORDER    = "#b0b0b0"
_L_FG        = "#111111"
_L_FG_DIM    = "#555555"
_L_ACCENT    = "#2874a6"
_L_ACCENT_H  = "#3498db"
_L_BTN_RED   = "#c0392b"
_L_BTN_RED_H = "#e74c3c"

_ROW_BG_EVEN = ("#e8e8e8", "#2a2a2a")
_ROW_BG_ODD  = ("#f5f5f5", "#222222")
_ROW_BG_DUP  = ("#fcd5d5", "#4a1818")
_ROW_BG_ACT  = ("#fff0b3", "#4a3800")
_ROW_BG_DONE = ("#c3e6cb", "#0d3318")
_ROW_BG_FAIL = ("#f5c6cb", "#3a0d10")

_TEXT_DARK      = "#111111"
_TEXT_LIGHT     = "#eeeeee"
_TEXT_DIM_DARK  = "#444444"
_TEXT_DIM_LIGHT = "#aaaaaa"


def _is_dark() -> bool:
    """Detect OS dark mode without importing CTk.
    Cached at module level — mode doesn't change during a session.
    """
    return _DARK_MODE

def _detect_dark_mode() -> bool:
    """One-time OS dark mode detection. No CTk, no global hooks."""
    import sys
    if sys.platform == "win32":
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
            val, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            winreg.CloseKey(key)
            return val == 0   # 0 = dark, 1 = light
        except Exception:
            pass
    elif sys.platform == "darwin":
        try:
            import subprocess
            result = subprocess.run(
                ["defaults", "read", "-g", "AppleInterfaceStyle"],
                capture_output=True, text=True, timeout=1)
            return result.stdout.strip().lower() == "dark"
        except Exception:
            pass
    # Linux / fallback — check GTK theme name
    try:
        import subprocess
        result = subprocess.run(
            ["gsettings", "get", "org.gnome.desktop.interface", "gtk-theme"],
            capture_output=True, text=True, timeout=1)
        return "dark" in result.stdout.lower()
    except Exception:
        pass
    return True   # default dark

_DARK_MODE: bool = _detect_dark_mode()


def _browse_for_folder(parent: tk.Tk, title: str) -> str | None:
    """Folder picker that shows MTP devices (phones/cameras) on Windows.

    Uses a PowerShell FolderBrowserDialog via subprocess — this is the modern
    Windows shell picker and correctly enumerates MTP-connected phones under
    "This PC".  Runs in a background thread so the tk event loop stays live.

    macOS / Linux: standard filedialog.askdirectory().
    """
    import sys
    if sys.platform != "win32":
        return filedialog.askdirectory(title=title, parent=parent) or None

    import queue
    import subprocess
    import threading

    # PowerShell script using Shell.Application.BrowseForFolder.
    # Unlike .NET FolderBrowserDialog, this COM method enables OK for virtual/MTP
    # folders — the result's .Self.Path gives the filesystem path when available,
    # or an empty string for pure MTP items (which we surface as a display name).
    #
    # Flags: 0x40 = BIF_USENEWUI (modern resizable dialog)
    #        NO BIF_RETURNONLYFSDIRS (0x01) — that would grey OK on MTP
    # Root:  17 = ssfDRIVES = "This PC" — shows drives + MTP devices directly
    safe_title = title.replace("'", "").replace('"', "")
    ps_script = "\n".join([
        "$sh = New-Object -ComObject Shell.Application",
        # BrowseForFolder(hwnd, title, flags, rootFolder)
        # flags=0x40 (BIF_USENEWUI only, no FS restriction)
        "$f = $sh.BrowseForFolder(0, '" + safe_title + "', 0x40, 17)",
        "if ($f) {",
        "    $path = $f.Self.Path",
        "    if ($path) { Write-Output $path }",
        "    else { Write-Output $f.Title }",
        "}",
    ])

    result_q: "queue.Queue[str | None]" = queue.Queue()

    def _worker() -> None:
        try:
            proc = subprocess.Popen(
                ["powershell", "-NoProfile", "-NonInteractive",
                 "-WindowStyle", "Hidden", "-Command", ps_script],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True,
            )
            # Register process on parent so _on_close can terminate it
            try:
                parent._folder_picker_proc = proc
            except Exception:
                pass
            stdout, _ = proc.communicate(timeout=300)
            path = stdout.strip()
            result_q.put(path if path else None)
        except Exception:
            result_q.put(None)
        finally:
            try:
                parent._folder_picker_proc = None
            except Exception:
                pass

    t = threading.Thread(target=_worker, daemon=True, name="FolderPicker")
    t.start()

    # Pump the tk event loop while waiting so the window stays responsive
    while t.is_alive():
        try:
            parent.update()
        except Exception:
            break
        t.join(timeout=0.05)

    try:
        return result_q.get_nowait()
    except queue.Empty:
        return None


class _Btn(tk.Button):
    def __init__(self, parent, text, command=None, width=0, variant="primary", **kw):
        d = _is_dark()
        if variant == "danger":
            bg, hbg = (_D_BTN_RED, _D_BTN_RED_H) if d else (_L_BTN_RED, _L_BTN_RED_H)
        else:
            bg, hbg = (_D_ACCENT, _D_ACCENT_H) if d else (_L_ACCENT, _L_ACCENT_H)
        super().__init__(parent, text=text, command=command,
                         bg=bg, fg="#ffffff", activebackground=hbg, activeforeground="#ffffff",
                         relief="flat", bd=0, padx=12, pady=5,
                         font=("TkDefaultFont", 10), cursor="hand2", **kw)
        if width:
            self.configure(width=width)
        self._bg, self._hbg = bg, hbg
        self.bind("<Enter>", lambda _e: self.configure(bg=self._hbg))
        self.bind("<Leave>", lambda _e: self.configure(bg=self._bg))

    def configure(self, **kw):
        if "state" in kw:
            d = _is_dark()
            if kw["state"] == "disabled":
                kw.setdefault("bg", _D_BORDER if d else _L_BORDER)
                kw.setdefault("fg", _D_FG_DIM if d else _L_FG_DIM)
            else:
                kw.setdefault("bg", self._bg)
                kw.setdefault("fg", "#ffffff")
        super().configure(**kw)


class MainWindow(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self._settings      = Settings.load()
        self._entries:      list[FileEntry] = []
        self._row_widgets:  list[_FileRow]  = []
        self._worker:       ImportWorker | None = None
        self._scan_complete = False
        self._preview_visible = False
        self._scan_stop     = threading.Event()
        self._folder_picker_proc = None   # PowerShell picker subprocess

        d = _is_dark()
        self.configure(bg=_D_BG if d else _L_BG)

        geom = f"{self._settings.window_width}x{self._settings.window_height}"
        if self._settings.window_x >= 0 and self._settings.window_y >= 0:
            geom += f"+{self._settings.window_x}+{self._settings.window_y}"
        self.geometry(geom)
        self.title("ImportMedia")
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self._apply_ttk_style()
        self._build_ui()
        self._populate_history()

    def _apply_ttk_style(self) -> None:
        d   = _is_dark()
        bg  = _D_BG      if d else _L_BG
        sfg = _D_FG      if d else _L_FG
        sbg = _D_SURFACE if d else _L_SURFACE
        acc = _D_ACCENT  if d else _L_ACCENT
        brd = _D_BORDER  if d else _L_BORDER
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(".", background=bg, foreground=sfg,
            fieldbackground=sbg, bordercolor=brd, troughcolor=sbg,
            selectbackground=acc, selectforeground="#ffffff", font=("TkDefaultFont", 10))
        style.configure("TCombobox", background=sbg, foreground=sfg,
            fieldbackground=sbg, arrowcolor=sfg, bordercolor=brd,
            lightcolor=brd, darkcolor=brd)
        style.map("TCombobox",
            fieldbackground=[("readonly", sbg)],
            selectbackground=[("readonly", sbg)],
            selectforeground=[("readonly", sfg)])
        style.configure("TScrollbar", background=sbg, troughcolor=bg,
            arrowcolor=sfg, bordercolor=brd, lightcolor=brd, darkcolor=brd)
        style.map("TScrollbar", background=[("active", acc)])
        style.configure("TCheckbutton", background=bg, foreground=sfg)
        style.map("TCheckbutton",
            background=[("active", bg)],
            indicatorcolor=[("selected", acc)])
        style.configure("Horizontal.TProgressbar",
            background=acc, troughcolor=sbg,
            bordercolor=brd, lightcolor=acc, darkcolor=acc)
        style.configure("TEntry", fieldbackground=sbg, foreground=sfg,
            insertcolor=sfg, bordercolor=brd, lightcolor=brd, darkcolor=brd)
        style.configure("TNotebook", background=bg, bordercolor=brd)
        style.configure("TNotebook.Tab", background=sbg, foreground=sfg,
            padding=(12, 6), bordercolor=brd)
        style.map("TNotebook.Tab",
            background=[("selected", acc)],
            foreground=[("selected", "#ffffff")])

    def _build_ui(self) -> None:
        d  = _is_dark()
        bg = _D_BG if d else _L_BG
        self._notebook = ttk.Notebook(self)
        self._notebook.pack(fill="both", expand=True, padx=6, pady=6)
        self._tab_import = tk.Frame(self._notebook, bg=bg)
        self._tab_prefs  = tk.Frame(self._notebook, bg=bg)
        self._tab_about  = tk.Frame(self._notebook, bg=bg)
        self._notebook.add(self._tab_import, text="Import")
        self._notebook.add(self._tab_prefs,  text="Preferences")
        self._notebook.add(self._tab_about,  text="About")
        self._build_import_tab(self._tab_import)
        self._build_prefs_tab(self._tab_prefs)
        self._build_about_tab(self._tab_about)
        self._notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)

    def _on_tab_changed(self, _event=None) -> None:
        """Re-apply sash position when switching back to the Import tab.
        Without this, returning from Prefs/About can leave the preview panel
        ghost-visible because the PanedWindow was unmapped while hidden."""
        selected = self._notebook.select()
        if selected == str(self._tab_import):
            # Two deferred calls: first fires before layout settles,
            # second ensures sash is correct after geometry is finalised.
            self.after(10,  self._reapply_sash)
            self.after(100, self._reapply_sash)

    def _reapply_sash(self) -> None:
        """Set sash to correct position based on current preview visibility."""
        if self._preview_visible:
            try:
                total  = self._paned.winfo_width()
                pw     = self._settings.preview_pane_width
                sash_x = max(200, total - pw)
                self._paned.sash_place(0, sash_x, 0)
            except Exception:
                pass
        else:
            self._hide_sash()

    def _build_import_tab(self, parent: tk.Frame) -> None:
        d   = _is_dark()
        bg  = _D_BG      if d else _L_BG
        sfg = _D_FG      if d else _L_FG
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(3, weight=1)

        src_row = tk.Frame(parent, bg=bg)
        src_row.grid(row=0, column=0, sticky="ew", pady=(4, 2), padx=4)
        src_row.columnconfigure(1, weight=1)
        tk.Label(src_row, text="Source", bg=bg, fg=sfg,
                 font=("TkDefaultFont", 11, "bold"),
                 width=10, anchor="w").grid(row=0, column=0, padx=(0, 6))
        self._source_var = tk.StringVar()
        self._source_combo = ttk.Combobox(src_row, textvariable=self._source_var, values=[])
        self._source_combo.grid(row=0, column=1, sticky="ew", padx=4)
        self._source_combo.bind("<<ComboboxSelected>>", self._on_path_changed)
        self._source_combo.bind("<Return>", self._on_path_changed)
        _Btn(src_row, "Browse", self._browse_source, width=8).grid(row=0, column=2, padx=(4, 0))

        dst_row = tk.Frame(parent, bg=bg)
        dst_row.grid(row=1, column=0, sticky="ew", pady=(2, 2), padx=4)
        dst_row.columnconfigure(1, weight=1)
        tk.Label(dst_row, text="Destination", bg=bg, fg=sfg,
                 font=("TkDefaultFont", 11, "bold"),
                 width=10, anchor="w").grid(row=0, column=0, padx=(0, 6))
        self._dest_var = tk.StringVar()
        self._dest_combo = ttk.Combobox(dst_row, textvariable=self._dest_var, values=[])
        self._dest_combo.grid(row=0, column=1, sticky="ew", padx=4)
        self._dest_combo.bind("<<ComboboxSelected>>", self._on_path_changed)
        self._dest_combo.bind("<Return>", self._on_path_changed)
        _Btn(dst_row, "Browse", self._browse_dest, width=8).grid(row=0, column=2, padx=(4, 0))

        scan_row = tk.Frame(parent, bg=bg)
        scan_row.grid(row=2, column=0, sticky="ew", pady=(6, 4), padx=4)
        self._scan_btn = _Btn(scan_row, "⟳  Scan", self._on_scan, width=9)
        self._scan_btn.pack(side="left", padx=(0, 8))
        self._select_all_btn = _Btn(scan_row, "☑  Select All", self._on_select_all, width=12)
        self._select_all_btn.pack(side="left")
        self._select_all_btn.configure(state="disabled")
        self._select_all_state = True

        self._paned = tk.PanedWindow(parent, orient=tk.HORIZONTAL,
                                     sashwidth=6, sashrelief="flat",
                                     bg=_D_BORDER if d else _L_BORDER, borderwidth=0)
        self._paned.grid(row=3, column=0, sticky="nsew", pady=(0, 4), padx=4)
        self._file_table = _FileTable(self._paned, on_row_click=self._on_row_click)
        self._paned.add(self._file_table, stretch="always", minsize=300)
        self._preview_panel = _PreviewPanel(self._paned, on_close=self._close_preview)
        self._paned.add(self._preview_panel, stretch="never", minsize=0, width=0)
        self._paned.bind("<B1-Motion>", self._on_sash_drag)
        self.after(50,  self._hide_sash)
        self.after(300, self._hide_sash)

        bot = tk.Frame(parent, bg=bg)
        bot.grid(row=4, column=0, sticky="ew", pady=(4, 2), padx=4)
        self._run_btn = _Btn(bot, "Run", self._on_run, width=8)
        self._run_btn.pack(side="left", padx=(0, 6))
        self._run_btn.configure(state="disabled")
        self._terminate_btn = _Btn(bot, "Terminate", self._on_terminate, width=9, variant="danger")
        self._terminate_btn.pack(side="left", padx=(0, 14))
        self._terminate_btn.configure(state="disabled")
        tk.Label(bot, text="|", bg=bg, fg=_D_FG_DIM if d else _L_FG_DIM).pack(side="left", padx=(0, 12))
        tk.Label(bot, text="Operation:", bg=bg, fg=sfg).pack(side="left", padx=(0, 4))
        self._op_var = tk.StringVar(value="Copy")
        ttk.Combobox(bot, textvariable=self._op_var, values=["Copy", "Move"],
                     width=8, state="readonly").pack(side="left", padx=(0, 12))
        self._delete_unchecked_var = tk.BooleanVar(value=self._settings.delete_unchecked_on_move)
        ttk.Checkbutton(bot, text="Delete unchecked on Move",
                        variable=self._delete_unchecked_var).pack(side="left", padx=(0, 16))
        tk.Label(bot, text="|", bg=bg, fg=_D_FG_DIM if d else _L_FG_DIM).pack(side="left", padx=(0, 12))
        for label, var_attr, w in [("Checked:", "_checked_var", 4),
                                    ("Processed:", "_processed_var", 4),
                                    ("Total:", "_total_var", 4)]:
            setattr(self, var_attr, tk.StringVar(value="0"))
            tk.Label(bot, text=label, bg=bg, fg=sfg).pack(side="left")
            tk.Label(bot, textvariable=getattr(self, var_attr), bg=bg, fg=sfg,
                     font=("TkDefaultFont", 11, "bold"), width=w).pack(side="left", padx=(2, 10))

        self._progress_var = tk.DoubleVar(value=0)
        self._progress = ttk.Progressbar(parent, variable=self._progress_var, maximum=1.0)
        self._progress.grid(row=5, column=0, sticky="ew", pady=(2, 0), padx=4)
        self._progress.grid_remove()

        self._status_var = tk.StringVar(value="Ready — choose source and destination, then click Scan.")
        tk.Label(parent, textvariable=self._status_var, bg=bg,
                 fg=_D_FG_DIM if d else _L_FG_DIM,
                 anchor="w", font=("TkDefaultFont", 10)).grid(
            row=6, column=0, sticky="ew", padx=6, pady=(2, 4))

    def _build_prefs_tab(self, parent: tk.Frame) -> None:
        d   = _is_dark()
        bg  = _D_BG      if d else _L_BG
        sbg = _D_SURFACE if d else _L_SURFACE
        sfg = _D_FG      if d else _L_FG
        frame = tk.Frame(parent, bg=sbg)
        frame.pack(padx=20, pady=20, anchor="nw")
        def lbl(r, text):
            tk.Label(frame, text=text, bg=sbg, fg=sfg, anchor="w", width=30).grid(
                row=r, column=0, sticky="w", padx=(12, 8), pady=8)
        self._photos_var = tk.StringVar(value=self._settings.photos_subdir)
        self._videos_var = tk.StringVar(value=self._settings.videos_subdir)
        self._rename_var = tk.BooleanVar(value=self._settings.process_renamed_files)
        self._thumbs_var = tk.BooleanVar(value=self._settings.show_thumbnails)
        lbl(0, "Photos subdirectory name")
        ttk.Entry(frame, textvariable=self._photos_var, width=22).grid(row=0, column=1, sticky="ew", padx=(0, 12), pady=8)
        lbl(1, "Videos subdirectory name")
        ttk.Entry(frame, textvariable=self._videos_var, width=22).grid(row=1, column=1, sticky="ew", padx=(0, 12), pady=8)
        lbl(2, "Process renamed files (duplicates)")
        ttk.Checkbutton(frame, variable=self._rename_var).grid(row=2, column=1, sticky="w", padx=(0, 12))
        lbl(3, "Show inline thumbnails")
        ttk.Checkbutton(frame, variable=self._thumbs_var).grid(row=3, column=1, sticky="w", padx=(0, 12))
        _Btn(frame, "Save Preferences", self._save_prefs).grid(
            row=4, column=0, columnspan=2, pady=(12, 12), padx=12, sticky="w")

    def _save_prefs(self) -> None:
        self._settings.photos_subdir            = self._photos_var.get().strip()
        self._settings.videos_subdir            = self._videos_var.get().strip()
        self._settings.process_renamed_files    = self._rename_var.get()
        self._settings.show_thumbnails          = self._thumbs_var.get()
        self._settings.delete_unchecked_on_move = self._delete_unchecked_var.get()
        self._settings.save()

    def _build_about_tab(self, parent: tk.Frame) -> None:
        d   = _is_dark()
        bg  = _D_BG      if d else _L_BG
        sbg = _D_SURFACE if d else _L_SURFACE
        sfg = _D_FG      if d else _L_FG
        dim = _D_FG_DIM  if d else _L_FG_DIM
        acc = _D_ACCENT  if d else _L_ACCENT
        frame = tk.Frame(parent, bg=sbg)
        frame.pack(padx=30, pady=30, anchor="nw")
        tk.Label(frame, text="ImportMedia", bg=sbg, fg=sfg,
                 font=("TkDefaultFont", 20, "bold")).grid(row=0, column=0, columnspan=2, pady=(8, 2), sticky="w", padx=12)
        tk.Label(frame, text="Version 0.1.0", bg=sbg, fg=dim,
                 font=("TkDefaultFont", 11)).grid(row=1, column=0, columnspan=2, pady=(0, 12), sticky="w", padx=12)
        tk.Label(frame, text="A cross-platform media import and organisation tool.\nImports photos and videos from SD cards or cameras\ninto a structured year/month folder layout.",
                 bg=sbg, fg=sfg, justify="left", font=("TkDefaultFont", 11)).grid(
            row=2, column=0, columnspan=2, pady=(0, 16), sticky="w", padx=12)
        links = [("GitHub Project", "https://github.com/samander/ImportMedia"),
                 ("Report an Issue", "https://github.com/samander/ImportMedia/issues"),
                 ("Releases", "https://github.com/samander/ImportMedia/releases")]
        for i, (label, url) in enumerate(links):
            tk.Label(frame, text=f"{label}:", bg=sbg, fg=sfg, anchor="w", width=16).grid(
                row=3+i, column=0, sticky="w", pady=3, padx=12)
            lnk = tk.Label(frame, text=url, bg=sbg, fg=acc, anchor="w", cursor="hand2",
                           font=("TkDefaultFont", 10, "underline"))
            lnk.grid(row=3+i, column=1, sticky="w", padx=(4, 12), pady=3)
            lnk.bind("<Button-1>", lambda _e, u=url: self._open_url(u))
        tk.Label(frame, text="Original Qt/C++ version by samander",
                 bg=sbg, fg=dim, font=("TkDefaultFont", 10)).grid(
            row=6, column=0, columnspan=2, sticky="w", pady=(16, 8), padx=12)

    @staticmethod
    def _open_url(url: str) -> None:
        import webbrowser; webbrowser.open(url)

    def _populate_history(self) -> None:
        src = self._settings.source_history
        dst = self._settings.dest_history
        self._source_combo.configure(values=src)
        self._dest_combo.configure(values=dst)
        if src: self._source_var.set(src[0])
        if dst: self._dest_var.set(dst[0])

    def _browse_source(self) -> None:
        d = _browse_for_folder(self, "Select Source Folder (including phone/camera)")
        if d:
            self._source_var.set(d); self._add_history("source", d); self._on_path_changed()
            # Show raw path in status bar so MTP path format is visible
            self._status_var.set(f"Source path: {d!r}")

    def _browse_dest(self) -> None:
        d = filedialog.askdirectory(title="Select Destination Directory")
        if d:
            self._dest_var.set(d); self._add_history("dest", d); self._on_path_changed()

    def _add_history(self, which: str, path: str) -> None:
        attr  = "source_history" if which == "source" else "dest_history"
        combo = self._source_combo if which == "source" else self._dest_combo
        hist  = getattr(self._settings, attr)
        if path in hist: hist.remove(path)
        hist.insert(0, path); hist[:] = hist[:10]
        combo.configure(values=hist); self._settings.save()

    def _on_path_changed(self, _value=None) -> None:
        self._reset_table()

    def _on_scan(self) -> None:
        source = self._source_var.get().strip()
        dest   = self._dest_var.get().strip()
        if not source: messagebox.showerror("Error", "Please select a source directory."); return
        if not dest:   messagebox.showerror("Error", "Please select a destination directory."); return
        self._reset_table()
        self._scan_btn.configure(state="disabled", text="Scanning\u2026")
        self._run_btn.configure(state="disabled")
        self._terminate_btn.configure(state="normal")
        self._status_var.set("Scanning\u2026 please wait.")
        self._scan_stop = threading.Event()
        threading.Thread(target=self._scan_worker, args=(Path(source), Path(dest)),
                         daemon=True, name="ScanThread").start()

    def _scan_worker(self, source: Path, dest: Path) -> None:
        try:
            src_str = str(source)
            if _is_mtp_path(src_str):
                entries = mtp_scan(
                    source_ns_path=src_str,
                    dest_root=dest,
                    photos_subdir=self._settings.photos_subdir,
                    videos_subdir=self._settings.videos_subdir,
                    allow_rename=True,
                )
            else:
                entries = scan(source_dir=source, dest_root=dest,
                               photos_subdir=self._settings.photos_subdir,
                               videos_subdir=self._settings.videos_subdir, allow_rename=True)
            self.after(0, lambda e=entries: self._on_scan_complete(e))
        except Exception as exc:
            self.after(0, lambda e=exc: self._on_scan_error(e))

    def _on_scan_error(self, exc: Exception) -> None:
        self._scan_btn.configure(state="normal", text="⟳  Scan")
        self._terminate_btn.configure(state="disabled")
        msg = str(exc)
        hint = (
            "\n\nIf scanning a phone or camera, try:\n"
            "  • Switch USB mode to File Transfer / MTP\n"
            "  • Copy files to a local folder first\n"
            "  • Use an SD card reader"
        ) if any(k in msg.lower() for k in ("mtp","permission","access","winapi","invalid")) else ""
        self._status_var.set(f"Scan failed: {msg}")
        messagebox.showerror("Scan Failed", f"Could not scan the source folder:\n\n{msg}{hint}")

    def _on_scan_complete(self, entries: list[FileEntry]) -> None:
        self._entries = entries; self._scan_complete = True
        self._scan_btn.configure(state="normal", text="⟳  Scan")
        self._terminate_btn.configure(state="disabled")
        self._total_var.set(str(len(entries))); self._processed_var.set("0")
        show_thumbs = self._settings.show_thumbnails; self._row_widgets = []
        self._file_table.begin_batch()
        for entry in entries:
            self._row_widgets.append(self._file_table.add_row(entry, show_thumbs))
        self._file_table.end_batch()
        if not entries:
            self._file_table.show_empty()
            self._status_var.set("Scan complete — no media files found."); return
        process_renamed = self._rename_var.get()
        for entry, row in zip(entries, self._row_widgets):
            if entry.renamed: row.set_checked(process_renamed)
        renamed_count = sum(1 for e in entries if e.renamed)
        clean_count   = len(entries) - renamed_count
        if renamed_count == 0:
            self._status_var.set(f"Scan complete — {len(entries)} file{'s' if len(entries)!=1 else ''} found. Ready to run.")
        else:
            self._status_var.set(f"Scan complete — {clean_count} new, {renamed_count} possible duplicate{'s' if renamed_count!=1 else ''} (red rows). {'Checked' if process_renamed else 'Unchecked'} per Preferences.")
        self._checked_var.set(str(sum(1 for r in self._row_widgets if r.is_checked())))
        self._select_all_btn.configure(state="normal", text="☑  Select All")
        self._select_all_state = True
        self._run_btn.configure(state="normal")

    def _on_row_click(self, entry: FileEntry) -> None:
        threading.Thread(target=self._load_preview, args=(entry,), daemon=True).start()

    def _load_preview(self, entry: FileEntry) -> None:
        img = make_preview(entry.source, (2000, 2000))
        if img: self.after(0, lambda i=img: self._show_preview(entry, i))

    def _hide_sash(self) -> None:
        try: self._paned.sash_place(0, self._paned.winfo_width(), 0)
        except Exception: pass

    def _show_preview(self, entry: FileEntry, pil_img: object) -> None:
        if not self._preview_visible:
            self._preview_visible = True
            self._paned.update_idletasks()
            total  = self._paned.winfo_width()
            sash_x = max(200, total - self._settings.preview_pane_width)
            self._paned.sash_place(0, sash_x, 0)
        self._preview_panel.show(entry, pil_img)

    def _on_sash_drag(self, _event: object) -> None:
        if not self._preview_visible: return
        try:
            sash_x = self._paned.sash_coord(0)[0]; total = self._paned.winfo_width()
            if total > 10: self._settings.preview_pane_width = max(100, total - sash_x)
        except Exception: pass

    def _close_preview(self) -> None:
        if not self._preview_visible: return
        try:
            sash_x = self._paned.sash_coord(0)[0]; total = self._paned.winfo_width()
            self._settings.preview_pane_width = max(100, total - sash_x)
        except Exception: pass
        self._preview_visible = False; self._hide_sash()

    def _on_run(self) -> None:
        if not self._entries: return
        operation        = Operation.COPY if self._op_var.get() == "Copy" else Operation.MOVE
        delete_unchecked = self._delete_unchecked_var.get() and operation == Operation.MOVE
        checked = []; unchecked = []
        for entry, row in zip(self._entries, self._row_widgets):
            (checked if row.is_checked() else unchecked).append((entry, row))
        if delete_unchecked and unchecked:
            threading.Thread(target=delete_files, args=([e for e, _ in unchecked],), daemon=True).start()
        if not checked: messagebox.showinfo("Nothing to do", "No files are checked."); return
        checked_entries = [e for e, _ in checked]; checked_rows = [r for _, r in checked]
        self._run_btn.configure(state="disabled"); self._scan_btn.configure(state="disabled")
        self._terminate_btn.configure(state="normal")
        self._progress_var.set(0); self._progress.grid()
        self._processed_var.set("0"); self._total_var.set(str(len(checked_entries)))
        self._status_var.set(f"Running {self._op_var.get().lower()}… 0 / {len(checked_entries)} files")
        self._worker = ImportWorker(
            entries=checked_entries, operation=operation,
            on_start=lambda e, rows=checked_rows: self._on_file_start(e, rows),
            on_file=lambda e, ok, rows=checked_rows: self._on_file_done(e, ok, rows),
            on_progress=self._on_progress_update, on_done=self._on_job_done)
        self._worker.start()

    def _on_select_all(self) -> None:
        self._select_all_state = not self._select_all_state
        for row in self._row_widgets: row.set_checked(self._select_all_state)
        self._select_all_btn.configure(text="☑  Select All" if not self._select_all_state else "☐  Deselect All")
        self._checked_var.set(str(sum(1 for r in self._row_widgets if r.is_checked())))

    def _on_terminate(self) -> None:
        if hasattr(self, "_scan_stop"): self._scan_stop.set()
        if self._worker: self._worker.stop()
        self._terminate_btn.configure(state="disabled"); self._status_var.set("Terminated.")

    def _on_file_start(self, entry: FileEntry, rows: list) -> None:
        for row in rows:
            if row.source_path == entry.source:
                self.after(0, lambda r=row: r.set_bg(_ROW_BG_ACT))
                self.after(0, lambda r=row: self._file_table.scroll_to_row(r.grid_row))
                break

    def _on_file_done(self, entry: FileEntry, ok: bool, rows: list) -> None:
        for row in rows:
            if row.source_path == entry.source:
                self.after(0, lambda r=row, b=_ROW_BG_DONE if ok else _ROW_BG_FAIL: r.set_bg(b))
                break

    def _on_progress_update(self, done: int, total: int, bytes_done: int, bytes_total: int) -> None:
        pct = bytes_done / bytes_total if bytes_total > 0 else 0
        self.after(0, lambda p=pct: self._progress_var.set(p))
        self.after(0, lambda d=done: self._processed_var.set(str(d)))
        self.after(0, lambda d=done, t=total: self._status_var.set(f"Running {self._op_var.get().lower()}… {d} / {t} files"))

    def _on_job_done(self, success: int, errors: int, bytes_done: int) -> None:
        mb = bytes_done / 1_048_576
        size_str = f"{mb/1024:.2f} GB" if mb >= 1024 else f"{mb:.1f} MB"
        summary = (f"⚠  Complete — {success} succeeded, {errors} failed, {size_str} transferred."
                   if errors else f"✓  Complete — {success} file{'s' if success!=1 else ''} transferred ({size_str}).")
        self.after(0, lambda s=summary: self._status_var.set(s))
        self.after(0, self._on_job_done_ui)

    def _on_job_done_ui(self) -> None:
        self._scan_complete = False
        self._run_btn.configure(state="disabled"); self._scan_btn.configure(state="normal")
        self._terminate_btn.configure(state="disabled"); self._progress_var.set(1.0)

    def _reset_table(self) -> None:
        self._scan_complete = False; self._close_preview()
        self._file_table.clear(); self._row_widgets = []; self._entries = []
        self._progress.grid_remove(); self._progress_var.set(0)
        self._processed_var.set("0"); self._checked_var.set("0"); self._total_var.set("0")
        self._select_all_btn.configure(state="disabled", text="☑  Select All")
        self._select_all_state = True; self._run_btn.configure(state="disabled")

    def _on_close(self) -> None:
        if self._worker: self._worker.stop()
        self._settings.window_width  = self.winfo_width()
        self._settings.window_height = self.winfo_height()
        self._settings.window_x      = self.winfo_x()
        self._settings.window_y      = self.winfo_y()
        if self._preview_visible:
            try:
                sash_x = self._paned.sash_coord(0)[0]; total = self._paned.winfo_width()
                self._settings.preview_pane_width = max(100, total - sash_x)
            except Exception: pass
        self._settings.save()
        # Kill any open folder picker dialog (PowerShell subprocess)
        if self._folder_picker_proc is not None:
            try:
                self._folder_picker_proc.kill()
            except Exception:
                pass
        self.destroy()


class _FileTable(tk.Frame):
    def __init__(self, parent: object, on_row_click: object = None) -> None:
        d  = _is_dark()
        bg = _D_BG if d else _L_BG
        super().__init__(parent, bg=bg)
        self._on_row_click = on_row_click
        self._rows:      list[_FileRow] = []
        self._batch      = False
        self._empty_win: int | None = None
        self._build()

    def _build(self) -> None:
        d   = _is_dark()
        bg  = _D_BG     if d else _L_BG
        hbg = _D_HEADER if d else _L_HEADER
        hfg = _D_FG     if d else _L_FG
        hdr = tk.Frame(self, bg=hbg, height=28)
        hdr.pack(fill="x", side="top"); hdr.pack_propagate(False)
        for col, (name, width, stretch) in enumerate(zip(_COL_HEADERS, _COL_WIDTHS, _COL_STRETCH)):
            hdr.columnconfigure(col, weight=1 if stretch else 0, minsize=width)
        for col, (name, _w, _s) in enumerate(zip(_COL_HEADERS, _COL_WIDTHS, _COL_STRETCH)):
            tk.Label(hdr, text=name, anchor="w", font=("TkDefaultFont", 10, "bold"),
                     bg=hbg, fg=hfg).grid(row=0, column=col, sticky="ew", padx=4, pady=4)
        self._canvas = tk.Canvas(self, borderwidth=0, highlightthickness=0, bg=bg)
        sb = ttk.Scrollbar(self, orient="vertical", command=self._canvas.yview)
        self._canvas.configure(yscrollcommand=sb.set, yscrollincrement=_ROW_HEIGHT + 1)
        sb.pack(side="right", fill="y")
        self._canvas.pack(side="left", fill="both", expand=True)
        self._body = tk.Frame(self._canvas, bg=bg)
        self._body.grid_propagate(False)
        self._content_h = 1
        self._win = self._canvas.create_window((0, 0), window=self._body, anchor="nw")
        self._sr_job = None; self._drag_active = False; self._drag_job = None

        def _freeze():
            for col, stretch in enumerate(_COL_STRETCH):
                if stretch:
                    self._body.columnconfigure(col, weight=0)
                    for row in self._rows: row.columnconfigure(col, weight=0)

        def _thaw():
            self._drag_active = False; self._drag_job = None
            for col, stretch in enumerate(_COL_STRETCH):
                if stretch:
                    self._body.columnconfigure(col, weight=1)
                    for row in self._rows: row.columnconfigure(col, weight=1)
            self._refresh_sr()

        def _on_resize(e):
            self._canvas.itemconfig(self._win, width=e.width)
            if self._row_count == 0: return
            if not self._drag_active: self._drag_active = True; _freeze()
            if self._drag_job: self.after_cancel(self._drag_job)
            self._drag_job = self.after(150, _thaw)
            if self._sr_job: self.after_cancel(self._sr_job)
            self._sr_job = self.after(150, self._refresh_sr)

        self._canvas.bind("<Configure>", _on_resize)
        self._canvas.bind_all("<MouseWheel>", self._on_wheel)
        self._canvas.bind_all("<Button-4>",   self._on_wheel)
        self._canvas.bind_all("<Button-5>",   self._on_wheel)
        for col, (width, stretch) in enumerate(zip(_COL_WIDTHS, _COL_STRETCH)):
            self._body.columnconfigure(col, weight=1 if stretch else 0, minsize=width)
        self._row_count = 0
        self._empty_lbl = tk.Label(self._canvas, text="No media files found.",
                                   fg="gray", bg=bg, font=("TkDefaultFont", 12))

    def _refresh_sr(self) -> None:
        self._sr_job = None
        if self._row_count > 0:
            bbox = self._canvas.bbox("all")
            if bbox: self._canvas.configure(scrollregion=bbox)

    def begin_batch(self) -> None:
        self._batch = True; self._body.unbind("<Configure>")

    def _update_sr(self) -> None:
        if self._row_count == 0:
            self._content_h = 1; self._body.configure(height=1)
            self._canvas.configure(scrollregion=(0, 0, 100, 1)); return
        h = self._row_count * _ROW_HEIGHT
        self._content_h = h; self._body.configure(height=h)
        self._canvas.configure(scrollregion=self._canvas.bbox("all") or (0, 0, 100, h))

    def end_batch(self) -> None:
        self._batch = False
        slot_h = _ROW_HEIGHT + 1
        for i in range(self._row_count): self._body.rowconfigure(i, minsize=slot_h, weight=0)
        self._update_sr(); self._canvas.yview_moveto(0)

    def add_row(self, entry: FileEntry, show_thumbnail: bool = True) -> "_FileRow":
        bg = (_ROW_BG_DUP if entry.renamed else
              _ROW_BG_EVEN if self._row_count % 2 == 0 else _ROW_BG_ODD)
        row = _FileRow(self._body, entry, bg, show_thumbnail,
                       row_index=self._row_count, on_click=self._on_row_click)
        row.grid(row=self._row_count, column=0, columnspan=_NCOLS, sticky="ew", pady=(0, 1))
        self._rows.append(row); self._row_count += 1; return row

    def clear(self) -> None:
        for w in self._body.winfo_children(): w.destroy()
        self._rows = []; self._row_count = 0; self._content_h = 1
        self._canvas.yview_moveto(0)
        if self._empty_win is not None:
            try: self._canvas.delete(self._empty_win)
            except Exception: pass
            self._empty_win = None

    def _on_wheel(self, event: tk.Event) -> None:
        if event.num == 4: units = -1
        elif event.num == 5: units = 1
        else: units = int(-event.delta / 120)
        if units > 0:
            sr = self._canvas.cget("scrollregion")
            try: sr_h = int(float(str(sr).split()[3]))
            except (IndexError, ValueError): sr_h = 0
            view_h = self._canvas.winfo_height()
            if sr_h > 0 and view_h > 0:
                top_f, _ = self._canvas.yview(); cur_top = top_f * sr_h
                max_top = sr_h - view_h; allowed = max(0, max_top - cur_top)
                move_px = units * (_ROW_HEIGHT + 1)
                if move_px > allowed:
                    if allowed <= 0: return
                    self._canvas.yview_moveto(max_top / sr_h); return
        self._canvas.yview_scroll(units, "units")

    def show_empty(self) -> None:
        w = self._canvas.winfo_width() or 400
        self._empty_win = self._canvas.create_window(w // 2, 60, window=self._empty_lbl, anchor="center")

    def scroll_to_row(self, row_index: int) -> None:
        if self._row_count == 0: return
        slot_h = _ROW_HEIGHT + 1
        sr = self._canvas.cget("scrollregion")
        try: sr_h = int(float(str(sr).split()[3]))
        except (IndexError, ValueError): sr_h = self._row_count * slot_h
        view_h = self._canvas.winfo_height()
        if sr_h <= view_h or view_h <= 0: return
        row_top = row_index * slot_h; row_bot = row_top + _ROW_HEIGHT
        top_f, bot_f = self._canvas.yview()
        vis_top = top_f * sr_h; vis_bot = bot_f * sr_h
        if row_top >= vis_top and row_bot <= vis_bot: return
        max_top = sr_h - view_h
        target  = row_top if row_top < vis_top else row_bot - view_h
        self._canvas.yview_moveto(max(0, min(target, max_top)) / sr_h)


class _FileRow(tk.Frame):
    _blank_image: tk.PhotoImage | None = None

    def __init__(self, parent: tk.Frame, entry: FileEntry, bg: tuple,
                 show_thumbnail: bool, row_index: int = 0, on_click: object = None) -> None:
        d = _is_dark(); color = bg[1] if d else bg[0]
        super().__init__(parent, bg=color, height=_ROW_HEIGHT)
        self.grid_propagate(False)
        self.source_path = entry.source; self._entry = entry
        self._on_click = on_click; self._bg_colors = bg
        self._current_bg = color; self._color = color; self.grid_row = row_index
        for col, (width, stretch) in enumerate(zip(_COL_WIDTHS, _COL_STRETCH)):
            self.columnconfigure(col, weight=1 if stretch else 0, minsize=width)
        self._check_var = tk.BooleanVar(value=True)
        self._build(entry, show_thumbnail)

    def _build(self, entry: FileEntry, show_thumbnail: bool) -> None:
        c = self._color; d = _is_dark()
        cb = tk.Checkbutton(self, variable=self._check_var, bg=c, activebackground=c,
                            relief="flat", bd=0, highlightthickness=0)
        cb.grid(row=0, column=0, padx=(4, 0), pady=4, sticky="w")
        if _FileRow._blank_image is None:
            _FileRow._blank_image = tk.PhotoImage(width=1, height=1)
        self._thumb_lbl = tk.Label(self, bg=c, image=_FileRow._blank_image,
                                   width=THUMB_SIZE[0], height=THUMB_SIZE[1], compound="center")
        self._thumb_lbl.grid(row=0, column=1, padx=2, pady=2, sticky="w")
        if show_thumbnail: _THUMB_EXECUTOR.submit(self._load_thumb)
        fg = _TEXT_LIGHT if d else _TEXT_DARK
        tk.Label(self, text=entry.source.name, bg=c, anchor="w", wraplength=0, fg=fg).grid(
            row=0, column=2, padx=4, pady=2, sticky="ew")
        try:
            p = entry.dest.parts; dest_text = f"{p[-4]}/{p[-3]}/{p[-2]}/{p[-1]}"
        except IndexError: dest_text = entry.dest.name
        dest_fg = ("#cc0000" if not d else "#ff8080") if entry.renamed else fg
        tk.Label(self, text=dest_text, bg=c, anchor="w", wraplength=0, fg=dest_fg).grid(
            row=0, column=3, padx=4, pady=2, sticky="ew")
        dfg = _TEXT_DIM_LIGHT if d else _TEXT_DIM_DARK
        tk.Label(self, text=entry.source.suffix.lstrip(".").upper(), bg=c, anchor="w", fg=dfg).grid(
            row=0, column=4, padx=4, pady=2, sticky="ew")
        try: p = entry.dest.parts; date_str = f"{p[-3]}/{p[-2]}"
        except IndexError: date_str = ""
        tk.Label(self, text=date_str, bg=c, anchor="w", fg=dfg).grid(
            row=0, column=5, padx=4, pady=2, sticky="ew")
        tk.Label(self, text=entry.display_size, bg=c, anchor="w", fg=dfg).grid(
            row=0, column=6, padx=4, pady=2, sticky="ew")
        self._bind_click_all(self)

    def _bind_click_all(self, widget: tk.Widget) -> None:
        widget.bind("<Button-1>", lambda _e: self._click(), add=True)
        for child in widget.winfo_children():
            child.bind("<Button-1>", lambda _e: self._click(), add=True)

    def _load_thumb(self) -> None:
        pil_img = make_thumbnail(self._entry.source, THUMB_SIZE)
        if pil_img:
            photo = ImageTk.PhotoImage(pil_img)
            self.after(0, lambda p=photo: self._set_thumb(p))

    def _set_thumb(self, photo: ImageTk.PhotoImage) -> None:
        self._photo_ref = photo; self._thumb_lbl.configure(image=photo)

    def _click(self) -> None:
        if self._on_click: self._on_click(self._entry)

    def is_checked(self) -> bool: return self._check_var.get()
    def set_checked(self, value: bool) -> None: self._check_var.set(value)
    def set_status(self, status: str) -> None: pass

    def set_bg(self, bg: tuple) -> None:
        d = _is_dark(); color = bg[1] if d else bg[0]
        if color == self._current_bg: return
        self._current_bg = color; self._recolor(self, color)

    def _recolor(self, widget: tk.Widget, color: str) -> None:
        try: widget.configure(bg=color)
        except tk.TclError: pass
        for child in widget.winfo_children(): self._recolor(child, color)


class _PreviewPanel(tk.Frame):
    def __init__(self, parent: object, on_close: object = None) -> None:
        d = _is_dark(); bg = _D_SURFACE if d else _L_SURFACE
        super().__init__(parent, bg=bg)
        self._on_close = on_close; self._pil_image = None
        self._entry: FileEntry | None = None
        self._last_size = (0, 0); self._resize_job = None; self._bg = bg
        self._rotation = 0   # degrees CW, multiple of 90
        self._build()

    def _build(self) -> None:
        d = _is_dark(); bg = self._bg; fg = _D_FG if d else _L_FG
        top = tk.Frame(self, bg=bg); top.pack(fill="x", padx=6, pady=(6, 0))
        tk.Button(top, text="✕", bg=bg, fg=fg, activebackground=bg, activeforeground=fg,
                  relief="flat", bd=0, padx=4, pady=2, font=("TkDefaultFont", 12),
                  command=self._close).pack(side="right")
        # Rotate buttons — CW and CCW
        btn_kw = dict(bg=bg, fg=fg, activebackground=bg, activeforeground=fg,
                      relief="flat", bd=0, padx=6, pady=2, font=("TkDefaultFont", 13))
        tk.Button(top, text="↻", command=self._rotate_cw,  **btn_kw).pack(side="right", padx=(0, 2))
        tk.Button(top, text="↺", command=self._rotate_ccw, **btn_kw).pack(side="right", padx=(0, 2))
        self._name_lbl = tk.Label(top, text="", bg=bg, fg=fg, anchor="w",
                                  font=("TkDefaultFont", 11, "bold"))
        self._name_lbl.pack(side="left", fill="x", expand=True)
        self._img_canvas = tk.Canvas(self, borderwidth=0, highlightthickness=0, bg="#1a1a1a")
        self._img_canvas.pack(fill="both", expand=True, padx=6, pady=4)
        self._info_lbl = tk.Label(self, text="", bg=bg, fg=fg, font=("TkDefaultFont", 10))
        self._info_lbl.pack(padx=6, pady=(0, 8))
        self._img_canvas.bind("<Configure>", self._on_canvas_resize)

    def show(self, entry: FileEntry, pil_image: object) -> None:
        self._entry = entry; self._pil_image = pil_image
        self._rotation = 0   # reset rotation for new image
        self._name_lbl.configure(text=entry.source.name)
        info = f"{entry.display_size}  •  {entry.source.suffix.upper().lstrip('.')}"
        if entry.renamed: info += "  ⚠ Will be renamed"
        self._info_lbl.configure(text=info)
        self._last_size = (0, 0); self._render()

    def _on_canvas_resize(self, _event: object) -> None:
        if self._pil_image is None: return
        if self._resize_job: self.after_cancel(self._resize_job)
        self._resize_job = self.after(120, self._render)

    def _render(self) -> None:
        self._resize_job = None
        if self._pil_image is None: return
        cw = max(self._img_canvas.winfo_width(), 100)
        ch = max(self._img_canvas.winfo_height(), 80)
        # Cache key includes rotation so rotation change always re-renders
        if (cw, ch, self._rotation) == self._last_size: return
        self._last_size = (cw, ch, self._rotation)
        from PIL import Image as _PIL
        img = self._pil_image.copy()
        if self._rotation:
            img = img.rotate(-self._rotation, expand=True)  # PIL rotates CCW, we want CW
        img.thumbnail((cw, ch), _PIL.LANCZOS)
        photo = ImageTk.PhotoImage(img); self._photo_ref = photo
        self._img_canvas.delete("all")
        self._img_canvas.create_image(cw // 2, ch // 2, image=photo, anchor="center")

    def _rotate_cw(self) -> None:
        """Rotate preview 90° clockwise."""
        self._rotation = (self._rotation + 90) % 360
        self._last_size = (0, 0, -1)   # force re-render
        self._render()

    def _rotate_ccw(self) -> None:
        """Rotate preview 90° counter-clockwise."""
        self._rotation = (self._rotation - 90) % 360
        self._last_size = (0, 0, -1)
        self._render()

    def _close(self) -> None:
        if self._on_close: self._on_close()
