"""DN Splitter - drop delivery-note PDFs, check the numbers, save one JPG per page."""
from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
from io import BytesIO
from pathlib import Path

import customtkinter as ctk
import pymupdf
from PIL import Image
from tkinter import filedialog, messagebox

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    HAS_DND = True
except Exception:          # app still works with the Browse button
    HAS_DND = False

import core

ACCENT = ("#2563eb", "#3b82f6")
STATUS = {   # status -> (label, colour)
    "ok": ("OK", ("#16a34a", "#22c55e")),
    "check": ("Check", ("#d97706", "#f59e0b")),
    "duplicate": ("Duplicate", ("#dc2626", "#ef4444")),
    "missing": ("Missing", ("#dc2626", "#ef4444")),
}
CARD = ("#ffffff", "#1f2430")
BG = ("#f3f4f6", "#141820")
MUTED = ("#6b7280", "#9ca3af")
CREDIT = "Developed by AMW Operations - Sithruwan"


class Row(ctk.CTkFrame):
    """One page: thumbnail of the number box, editable number, status pill."""

    def __init__(self, master, app, result: core.PageResult, multi_pdf: bool):
        super().__init__(master, fg_color=CARD, corner_radius=12)
        self.app, self.r = app, result
        self.grid_columnconfigure(2, weight=1)

        label = f"Page {result.page}"
        sub = Path(result.pdf).name if multi_pdf else ""
        left = ctk.CTkFrame(self, fg_color="transparent")
        left.grid(row=0, column=0, padx=(14, 8), pady=10, sticky="w")
        ctk.CTkLabel(left, text=label, font=ctk.CTkFont(size=14, weight="bold")).pack(anchor="w")
        if sub:
            ctk.CTkLabel(left, text=sub[:22], text_color=MUTED, font=ctk.CTkFont(size=11)).pack(anchor="w")

        img = Image.open(BytesIO(result.crop_png))
        w = 240
        h = max(1, int(img.height * w / img.width))
        self._img = ctk.CTkImage(light_image=img, dark_image=img, size=(w, min(h, 70)))
        thumb = ctk.CTkLabel(self, image=self._img, text="", cursor="hand2")
        thumb.grid(row=0, column=1, padx=8, pady=8)
        thumb.bind("<Button-1>", lambda e: app.preview(result))

        self.var = ctk.StringVar(value=result.number)
        self.entry = ctk.CTkEntry(self, textvariable=self.var, width=150, height=38,
                                  font=ctk.CTkFont(size=18, weight="bold"), justify="center")
        self.entry.grid(row=0, column=2, padx=8, sticky="w")
        self.var.trace_add("write", self._edited)

        self.pill = ctk.CTkLabel(self, text="", corner_radius=10, width=86, height=26,
                                 text_color="white", font=ctk.CTkFont(size=12, weight="bold"))
        self.pill.grid(row=0, column=3, padx=8)
        self.note = ctk.CTkLabel(self, text="", text_color=MUTED, font=ctk.CTkFont(size=11), width=170, anchor="w")
        self.note.grid(row=0, column=4, padx=(0, 8))

        ctk.CTkButton(self, text="View", width=64, height=30, fg_color="transparent", border_width=1,
                      text_color=("gray20", "gray85"), border_color=("gray70", "gray40"),
                      hover_color=("gray90", "gray25"),
                      command=lambda: app.preview(result)).grid(row=0, column=5, padx=(4, 14))
        self.refresh()

    def _edited(self, *_):
        self.r.number = self.var.get().strip()
        self.app.schedule_validate()

    def refresh(self):
        text, colour = STATUS[self.r.status]
        self.pill.configure(text=text, fg_color=colour)
        self.note.configure(text=self.r.note)
        bad = self.r.status != "ok"
        self.entry.configure(border_color=STATUS[self.r.status][1] if bad else ("#d1d5db", "#3b4252"))


Base = (ctk.CTk, TkinterDnD.DnDWrapper) if HAS_DND else (ctk.CTk,)


class App(*Base):
    def __init__(self):
        super().__init__()
        if HAS_DND:
            self.TkdndVersion = TkinterDnD._require(self)
        self.settings = core.load_settings()
        ctk.set_appearance_mode(self.settings.get("theme", "dark"))
        self.title(f"DN Splitter  -  {CREDIT}")
        self.geometry("1060x760")
        self.minsize(900, 600)
        self.configure(fg_color=BG)
        self.pdfs: list[str] = []
        self.results: list[core.PageResult] = []
        self.rows: list[Row] = []
        self.q: queue.Queue = queue.Queue()
        self._validate_job = None
        self.busy = False
        self.only_issues = ctk.BooleanVar(value=False)
        self._build()
        if HAS_DND:
            self.drop_target_register(DND_FILES)
            self.dnd_bind("<<Drop>>", self._on_drop)
        self.after(60, self._poll)

    # ---------- layout ----------
    def _build(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 8))
        head.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(head, text="DN Splitter", font=ctk.CTkFont(size=24, weight="bold")).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(head, text="Split delivery-note PDFs into JPGs named by their Delivery Note No",
                     text_color=MUTED).grid(row=1, column=0, sticky="w")
        ctk.CTkLabel(head, text=CREDIT, text_color=ACCENT,
                     font=ctk.CTkFont(size=12, weight="bold")).grid(row=0, column=1, rowspan=2, padx=(0, 18))
        self.theme_btn = ctk.CTkSegmentedButton(head, values=["Light", "Dark"], command=self._theme, width=130)
        self.theme_btn.set(self.settings.get("theme", "dark").title())
        self.theme_btn.grid(row=0, column=2, rowspan=2, padx=8)
        ctk.CTkButton(head, text="⚙  Settings", width=110, command=self._settings_dialog,
                      fg_color="transparent", border_width=1, text_color=("gray20", "gray85"),
                      border_color=("gray70", "gray40"), hover_color=("gray90", "gray25")
                      ).grid(row=0, column=3, rowspan=2)

        # drop zone
        self.drop = ctk.CTkFrame(self, fg_color=CARD, corner_radius=16, border_width=2,
                                 border_color=("#93c5fd", "#2b4a7a"), height=130)
        self.drop.grid(row=1, column=0, sticky="ew", padx=24, pady=8)
        self.drop.grid_columnconfigure(0, weight=1)
        self.drop_title = ctk.CTkLabel(self.drop, text="⬇   Drop PDF files here",
                                       font=ctk.CTkFont(size=18, weight="bold"))
        self.drop_title.grid(row=0, column=0, pady=(22, 2))
        self.drop_sub = ctk.CTkLabel(self.drop, text="or click to browse  ·  you can add several PDFs at once"
                                     if HAS_DND else "click to browse for PDF files", text_color=MUTED)
        self.drop_sub.grid(row=1, column=0, pady=(0, 6))
        self.prog = ctk.CTkProgressBar(self.drop, progress_color=ACCENT, height=8)
        self.prog.set(0)
        self.prog.grid(row=2, column=0, sticky="ew", padx=40, pady=(4, 18))
        self.prog.grid_remove()
        for w in (self.drop, self.drop_title, self.drop_sub):
            w.bind("<Button-1>", lambda e: self._browse())
            w.configure(cursor="hand2")

        # review list
        mid = ctk.CTkFrame(self, fg_color="transparent")
        mid.grid(row=2, column=0, sticky="nsew", padx=24, pady=(8, 0))
        mid.grid_columnconfigure(0, weight=1)
        mid.grid_rowconfigure(1, weight=1)
        bar = ctk.CTkFrame(mid, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        bar.grid_columnconfigure(0, weight=1)
        self.summary = ctk.CTkLabel(bar, text="No pages yet", font=ctk.CTkFont(size=14, weight="bold"))
        self.summary.grid(row=0, column=0, sticky="w")
        ctk.CTkSwitch(bar, text="Show only pages to check", variable=self.only_issues,
                      command=self._relayout, progress_color=ACCENT).grid(row=0, column=1, padx=8)
        self.clear_btn = ctk.CTkButton(bar, text="Clear", width=70, command=self._clear,
                                       fg_color="transparent", border_width=1, text_color=("gray20", "gray85"),
                                       border_color=("gray70", "gray40"), hover_color=("gray90", "gray25"))
        self.clear_btn.grid(row=0, column=2)
        self.listbox = ctk.CTkScrollableFrame(mid, fg_color="transparent")
        self.listbox.grid(row=1, column=0, sticky="nsew")
        self.listbox.grid_columnconfigure(0, weight=1)
        self.empty = ctk.CTkLabel(self.listbox, text="Pages will show up here after you add a PDF.",
                                  text_color=MUTED)
        self.empty.grid(row=0, column=0, pady=60)

        # footer
        foot = ctk.CTkFrame(self, fg_color=CARD, corner_radius=0, height=72)
        foot.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        foot.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(foot, text="Save to", text_color=MUTED).grid(row=0, column=0, padx=(24, 8), pady=18)
        self.out_var = ctk.StringVar(value="")
        ctk.CTkEntry(foot, textvariable=self.out_var, height=36, placeholder_text="Output folder"
                     ).grid(row=0, column=1, sticky="ew")
        ctk.CTkButton(foot, text="Change…", width=90, height=36, command=self._pick_out,
                      fg_color="transparent", border_width=1, text_color=("gray20", "gray85"),
                      border_color=("gray70", "gray40"), hover_color=("gray90", "gray25")
                      ).grid(row=0, column=2, padx=8)
        self.open_btn = ctk.CTkButton(foot, text="Open folder", width=110, height=40, command=self._open_out,
                                      fg_color="transparent", border_width=1, text_color=("gray20", "gray85"),
                                      border_color=("gray70", "gray40"), hover_color=("gray90", "gray25"))
        self.open_btn.grid(row=0, column=3, padx=(0, 8))
        self.save_btn = ctk.CTkButton(foot, text="Save JPGs", width=150, height=40, fg_color=ACCENT,
                                      font=ctk.CTkFont(size=15, weight="bold"), command=self._save,
                                      state="disabled")
        self.save_btn.grid(row=0, column=4, padx=(0, 24))

    # ---------- adding files ----------
    def _on_drop(self, event):
        files = [f for f in self.tk.splitlist(event.data) if f.lower().endswith(".pdf")]
        if files:
            self._add(files)
        else:
            messagebox.showinfo("DN Splitter", "Please drop PDF files.")

    def _browse(self):
        if self.busy:
            return
        files = filedialog.askopenfilenames(title="Choose PDF files", filetypes=[("PDF files", "*.pdf")])
        if files:
            self._add(list(files))

    def _add(self, files):
        if self.busy:
            return
        files = [f for f in files if f not in self.pdfs]
        if not files:
            return
        self.pdfs += files
        if not self.out_var.get():
            self.out_var.set(str(Path(files[0]).parent / f"{Path(files[0]).stem}_JPG"))
        self._set_busy(True, f"Reading numbers from {len(files)} PDF(s)…")
        threading.Thread(target=self._scan_worker, args=(files,), daemon=True).start()

    def _scan_worker(self, files):
        try:
            totals = []
            for f in files:
                with pymupdf.open(f) as d:
                    totals.append(len(d))
            grand, done_before = sum(totals), 0
            for f, n in zip(files, totals):
                res = core.scan_pdf(f, self.settings,
                                    progress=lambda d, t, b=done_before: self.q.put(("prog", (b + d) / grand)))
                done_before += n
                self.q.put(("results", res))
            self.q.put(("scan_done", None))
        except Exception as e:
            self.q.put(("error", f"Could not read the PDF:\n{e}"))

    # ---------- main-thread updates ----------
    def _poll(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "prog":
                    self.prog.set(val)
                elif kind == "results":
                    self.results += val
                    core.validate(self.results, self.settings)
                    multi = len(self.pdfs) > 1
                    for r in val:
                        self.rows.append(Row(self.listbox, self, r, multi))
                    self._relayout()
                elif kind == "scan_done":
                    self._set_busy(False)
                elif kind == "save_done":
                    self._set_busy(False)
                    if messagebox.askyesno("Done", f"Saved {val} JPG files.\n\nOpen the folder?"):
                        self._open_out()
                elif kind == "error":
                    self._set_busy(False)
                    messagebox.showerror("DN Splitter", val)
        except queue.Empty:
            pass
        self.after(60, self._poll)

    def _set_busy(self, busy, text=None):
        self.busy = busy
        if busy:
            self.prog.set(0)
            self.prog.grid()
            self.drop_title.configure(text=text or "Working…")
            self.save_btn.configure(state="disabled")
        else:
            self.prog.grid_remove()
            self.drop_title.configure(text="⬇   Drop more PDF files here" if self.results else "⬇   Drop PDF files here")
            self.save_btn.configure(state="normal" if self.results else "disabled")

    def schedule_validate(self):
        if self._validate_job:
            self.after_cancel(self._validate_job)
        self._validate_job = self.after(250, self._revalidate)

    def _revalidate(self):
        self._validate_job = None
        core.validate(self.results, self.settings)
        for row in self.rows:
            row.refresh()
        self._update_summary()
        if self.only_issues.get():
            self._relayout()

    def _relayout(self):
        self.empty.grid_remove() if self.rows else self.empty.grid()
        show_all = not self.only_issues.get()
        try:
            focused = self.focus_get()
        except Exception:
            focused = None
        i = 0
        for row in self.rows:
            if show_all or row.r.status != "ok" or focused is row.entry._entry:
                row.grid(row=i + 1, column=0, sticky="ew", pady=4, padx=(0, 6))
                i += 1
            else:
                row.grid_remove()
        self._update_summary()

    def _update_summary(self):
        n = len(self.results)
        if not n:
            self.summary.configure(text="No pages yet")
            return
        bad = sum(r.status != "ok" for r in self.results)
        self.summary.configure(text=f"{n} pages   ·   {n - bad} OK   ·   {bad} to check" if bad
                               else f"{n} pages   ·   all numbers look good ✓")

    # ---------- preview ----------
    def preview(self, r: core.PageResult):
        win = ctk.CTkToplevel(self)
        win.title(f"{Path(r.pdf).name} - page {r.page}")
        win.geometry("640x880")
        win.after(100, win.lift)
        with pymupdf.open(r.pdf) as d:
            pix = d[r.page - 1].get_pixmap(dpi=90)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        scale = min(600 / img.width, 820 / img.height)
        size = (int(img.width * scale), int(img.height * scale))
        win._img = ctk.CTkImage(light_image=img, dark_image=img, size=size)
        ctk.CTkLabel(win, image=win._img, text="").pack(padx=20, pady=20)

    # ---------- saving ----------
    def _pick_out(self):
        d = filedialog.askdirectory(title="Choose output folder")
        if d:
            self.out_var.set(d)

    def _open_out(self):
        d = self.out_var.get()
        if not d or not os.path.isdir(d):
            messagebox.showinfo("DN Splitter", "The output folder doesn't exist yet.")
            return
        if sys.platform.startswith("win"):
            os.startfile(d)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", d])
        else:
            subprocess.Popen(["xdg-open", d])

    def _save(self):
        if self.busy or not self.results:
            return
        self._revalidate()
        bad = [r for r in self.results if r.status != "ok"]
        if bad:
            pages = ", ".join(f"p{r.page}" for r in bad[:8]) + (" …" if len(bad) > 8 else "")
            if not messagebox.askyesno("Some pages need a check",
                                       f"{len(bad)} page(s) still flagged ({pages}).\n\n"
                                       "Missing numbers are saved as <pdf>_pageNN.jpg and duplicates get _2.\n"
                                       "Save anyway?"):
                return
        out = self.out_var.get().strip()
        if not out:
            messagebox.showinfo("DN Splitter", "Choose an output folder first.")
            return
        self._set_busy(True, "Saving JPG files…")
        threading.Thread(target=self._save_worker, args=(out,), daemon=True).start()

    def _save_worker(self, out):
        try:
            n = len(core.export(self.results, out, self.settings,
                                progress=lambda d, t: self.q.put(("prog", d / t))))
            self.q.put(("save_done", n))
        except Exception as e:
            self.q.put(("error", f"Saving failed:\n{e}"))

    def _clear(self):
        if self.busy:
            return
        for row in self.rows:
            row.destroy()
        self.rows, self.results, self.pdfs = [], [], []
        self.out_var.set("")
        self._set_busy(False)
        self._relayout()

    # ---------- settings ----------
    def _theme(self, value):
        ctk.set_appearance_mode(value.lower())
        self.settings["theme"] = value.lower()
        core.save_settings(self.settings)

    def _settings_dialog(self):
        s = self.settings
        win = ctk.CTkToplevel(self)
        win.title("Settings")
        win.geometry("460x520")
        win.resizable(False, False)
        win.after(100, win.lift)
        win.grab_set()
        f = ctk.CTkFrame(win, fg_color="transparent")
        f.pack(fill="both", expand=True, padx=24, pady=20)
        f.grid_columnconfigure(1, weight=1)

        def row(r, label, widget, hint=""):
            ctk.CTkLabel(f, text=label).grid(row=r * 2, column=0, sticky="w", pady=(10, 0))
            widget.grid(row=r * 2, column=1, sticky="ew", pady=(10, 0))
            if hint:
                ctk.CTkLabel(f, text=hint, text_color=MUTED, font=ctk.CTkFont(size=11)
                             ).grid(row=r * 2 + 1, column=1, sticky="w")

        dpi = ctk.CTkSegmentedButton(f, values=["150", "200", "300"])
        dpi.set(str(s["dpi"]))
        row(0, "JPG resolution (DPI)", dpi, "150 = smaller files, 300 = sharper")
        qlab = ctk.CTkLabel(f, text=str(s["jpg_quality"]))
        qual = ctk.CTkSlider(f, from_=60, to=100, number_of_steps=40,
                             command=lambda v: qlab.configure(text=str(int(v))))
        qual.set(s["jpg_quality"])
        row(1, "JPG quality", qual)
        qlab.grid(row=3, column=1, sticky="e")
        prefix = ctk.CTkEntry(f)
        prefix.insert(0, s.get("prefix", ""))
        row(2, "Number starts with", prefix, "Optional - leave empty to skip this check")
        digits = ctk.CTkEntry(f)
        digits.insert(0, str(s["digits"]))
        row(3, "Digits in number", digits)
        box = ctk.CTkEntry(f)
        box.insert(0, ", ".join(f"{v:g}" for v in s["number_box"]))
        row(4, "Number area", box, "left, top, right, bottom as page fractions")

        def save():
            try:
                nb = [float(x) for x in box.get().split(",")]
                assert len(nb) == 4 and all(0 <= v <= 1 for v in nb) and nb[0] < nb[2] and nb[1] < nb[3]
                s.update(dpi=int(dpi.get()), jpg_quality=int(qual.get()), prefix=prefix.get().strip(),
                         digits=int(digits.get()), number_box=nb)
            except Exception:
                messagebox.showerror("Settings", "Please check the values.", parent=win)
                return
            core.save_settings(s)
            self._revalidate()
            win.destroy()

        def reset():
            theme = s.get("theme", "dark")
            s.clear()
            s.update(core.DEFAULT_SETTINGS, theme=theme)
            core.save_settings(s)
            win.destroy()

        btns = ctk.CTkFrame(f, fg_color="transparent")
        btns.grid(row=20, column=0, columnspan=2, sticky="ew", pady=(28, 0))
        ctk.CTkButton(btns, text="Reset defaults", fg_color="transparent", border_width=1,
                      text_color=("gray20", "gray85"), border_color=("gray70", "gray40"),
                      hover_color=("gray90", "gray25"), command=reset).pack(side="left")
        ctk.CTkButton(btns, text="Save", fg_color=ACCENT, command=save).pack(side="right")


if __name__ == "__main__":
    app = App()
    start = [a for a in sys.argv[1:] if a.lower().endswith(".pdf") and os.path.isfile(a)]
    if start:                       # PDFs dropped onto the .exe icon
        app.after(300, app._add, start)
    app.mainloop()
