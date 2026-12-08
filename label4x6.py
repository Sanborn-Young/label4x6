#!/usr/bin/env python3
"""label4x6 - Tkinter front end: pick a label PDF, adjust the crop, print preview
(exact printer bitmap) with live printer-offline status.

Crops a label PDF to its inked area, stands it upright (from text direction),
and places it on a 4.00 x 6.00 inch page at 100% scale (vector, via PyMuPDF).

Needs: pymupdf, pillow, pywin32 (for printing).
Usage: python label4x6.py [file.pdf]
Installed copy (install.ps1): C:/ProgramData/Label4x6, libraries bundled in its lib folder.

Copyright (C) 2026 Sanborn-Young
Licensed under the GNU Affero General Public License v3.0 - see LICENSE.
"""
import os
import sys

# an installed copy carries its own libraries in ./lib (shared by all Windows users)
_LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib")
if os.path.isdir(_LIB):
    import site
    sys.path.insert(0, _LIB)
    site.addsitedir(_LIB)          # runs pywin32.pth so win32print & co. load

import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import pymupdf

PT = 72.0
TARGET_W, TARGET_H = 4.0 * PT, 6.0 * PT   # 288 x 432
PREVIEW_H = 560                           # screen pixels for preview height
LABEL_HINTS = ("phenom", "421", "label", "thermal", "phomemo", "rollo", "zebra", "munbyn")

# text direction (PyMuPDF, y-down) -> degrees to pass show_pdf_page(rotate=)
DIR_TO_ROT = {(1, 0): 0, (0, -1): 270, (0, 1): 90, (-1, 0): 180}


# ---------------------------------------------------------------- core logic
def ink_bbox(page):
    r = pymupdf.Rect()
    for _kind, bb in page.get_bboxlog():
        r |= pymupdf.Rect(bb)
    r &= page.rect
    return None if r.is_empty else r


def ink_regions(page, gap=8):
    """Group the page's ink into separate blocks (items closer than `gap` pt merge).
    Returned largest first."""
    rects = []
    for _kind, bb in page.get_bboxlog():
        r = pymupdf.Rect(bb) & page.rect
        if not r.is_empty:
            rects.append(r)
    changed = True
    while changed:
        changed = False
        merged = []
        for r in rects:
            for i, m in enumerate(merged):
                if pymupdf.Rect(m.x0 - gap, m.y0 - gap, m.x1 + gap, m.y1 + gap).intersects(r):
                    merged[i] = m | r
                    changed = True
                    break
            else:
                merged.append(r)
        rects = merged
    return sorted(rects, key=lambda r: -r.get_area())


def auto_crop(page):
    """Best guess at the label area. If the page holds two or more big separate
    blocks (e.g. a shipping label plus a battery sticker), take the largest one."""
    bb = ink_bbox(page)
    if bb is None:
        return None
    regs = ink_regions(page)
    if len(regs) >= 2:
        total = bb.get_area()
        a0, a1 = regs[0].get_area() / total, regs[1].get_area() / total
        if a1 >= 0.25 and a0 + a1 >= 0.75:
            return regs[0]
    return bb


def detect_rotation(page, bbox):
    counts = {}
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            if not pymupdf.Rect(ln["bbox"]).intersects(bbox):
                continue
            d = (round(ln["dir"][0]), round(ln["dir"][1]))
            n = sum(len(s["text"]) for s in ln["spans"])
            counts[d] = counts.get(d, 0) + n
    if counts:
        return DIR_TO_ROT.get(max(counts, key=counts.get), 0)
    # no text (e.g. label is a picture): carriers usually lay a 4x6 label
    # sideways reading bottom-to-top on letter paper -> turn it clockwise
    return 270 if bbox.width > 1.2 * bbox.height else 0


def build_4x6(src, page_nums, rot_override, fill, pad_in, crops=None):
    """Return (new 4x6 doc, list of info strings).
    crops: optional {page_no: Rect} of user-chosen areas; others use auto_crop."""
    crops = crops or {}
    pad = pad_in * PT
    avail_w, avail_h = TARGET_W - 2 * pad, TARGET_H - 2 * pad
    out = pymupdf.open()
    info = []
    for pno in page_nums:
        page = src[pno]
        bb = crops.get(pno) or auto_crop(page)
        if bb is None or bb.is_empty:
            info.append(f"page {pno + 1}: blank, skipped")
            continue
        rot = detect_rotation(page, bb) if rot_override is None else rot_override
        rw, rh = (bb.height, bb.width) if rot in (90, 270) else (bb.width, bb.height)
        scale = min(avail_w / rw, avail_h / rh)
        if not fill:
            scale = min(scale, 1.0)
        w, h = rw * scale, rh * scale
        x0 = (TARGET_W - w) / 2
        y0 = (TARGET_H - h) / 2
        newp = out.new_page(width=TARGET_W, height=TARGET_H)
        newp.show_pdf_page(pymupdf.Rect(x0, y0, x0 + w, y0 + h), src, pno,
                           clip=bb, rotate=rot)
        kind = "your crop" if pno in crops else "auto crop"
        info.append(f"page {pno + 1}: {kind} {bb.width / PT:.2f}x{bb.height / PT:.2f}in, "
                    f"rotate {rot}, scale {scale * 100:.0f}%")
    return out, info


def next_version(path_stem):
    n = 1
    while os.path.exists(f"{path_stem} v{n:02d}.pdf"):
        n += 1
    return f"{path_stem} v{n:02d}.pdf"


# ---------------------------------------------------------------- printing
def list_printers():
    try:
        import win32print
        names = [p[2] for p in win32print.EnumPrinters(
            win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS)]
        default = win32print.GetDefaultPrinter()
        # prefer a label/thermal printer if one is installed
        for n in names:
            if any(k in n.lower() for k in LABEL_HINTS):
                default = n
                break
        return names, default
    except Exception:
        return [], ""


def printer_properties(hwnd, name, devmode):
    """Show the driver's own settings dialog; returns updated DEVMODE or None."""
    import win32con
    import win32print
    h = win32print.OpenPrinter(name)
    try:
        if devmode is None:
            devmode = win32print.GetPrinter(h, 2)["pDevMode"]
        r = win32print.DocumentProperties(
            hwnd, h, name, devmode, devmode,
            win32con.DM_IN_PROMPT | win32con.DM_IN_BUFFER | win32con.DM_OUT_BUFFER)
        return devmode if r == win32con.IDOK else None
    finally:
        win32print.ClosePrinter(h)


# Windows printer status bits (winspool.h)
STATUS_BITS = [
    (0x00000080, "offline"), (0x00001000, "not available"), (0x00000002, "error"),
    (0x00000010, "out of paper"), (0x00000040, "paper problem"), (0x00000008, "paper jam"),
    (0x00400000, "door/cover open"), (0x00100000, "needs attention"),
    (0x00000001, "paused"), (0x00000004, "deleting a job"),
]
ATTR_WORK_OFFLINE = 0x400


def printer_state(name):
    """Ask Windows about the printer. Returns dict: offline, problems, jobs.
    (Windows learns a USB printer is off when its port goes away; it can
    take a few seconds to notice after power is switched.)"""
    import win32print
    h = win32print.OpenPrinter(name)
    try:
        info = win32print.GetPrinter(h, 2)
        jobs = [(j["JobId"], j["pDocument"] or "?", j["Submitted"])
                for j in win32print.EnumJobs(h, 0, 999, 1)]
    finally:
        win32print.ClosePrinter(h)
    st, attr = info["Status"], info["Attributes"]
    problems = [txt for bit, txt in STATUS_BITS if st & bit]
    offline = bool(attr & ATTR_WORK_OFFLINE) or bool(st & (0x80 | 0x1000))
    if offline and "offline" not in problems:
        problems.insert(0, "offline")
    return {"offline": offline, "problems": problems, "jobs": jobs}


def delete_jobs(name, job_ids):
    import win32print
    h = win32print.OpenPrinter(name)
    try:
        for jid in job_ids:
            win32print.SetJob(h, jid, 0, None, win32print.JOB_CONTROL_DELETE)
    finally:
        win32print.ClosePrinter(h)


def _printer_dc(printer, devmode):
    import win32gui
    import win32print
    import win32ui
    if devmode is None:
        h = win32print.OpenPrinter(printer)
        devmode = win32print.GetPrinter(h, 2)["pDevMode"]
        win32print.ClosePrinter(h)
    return win32ui.CreateDCFromHandle(win32gui.CreateDC("WINSPOOL", printer, devmode)), devmode


def prepare_print(doc, printer, devmode):
    """Render every 4x6 page to the exact 1-bit bitmap the printer will receive,
    and work out exactly where it lands. Nothing is sent to the printer."""
    from PIL import Image
    hdc, devmode = _printer_dc(printer, devmode)
    try:
        dpx, dpy = hdc.GetDeviceCaps(88), hdc.GetDeviceCaps(90)      # LOGPIXELSX/Y
        area_w, area_h = hdc.GetDeviceCaps(8), hdc.GetDeviceCaps(10)  # HORZRES/VERTRES
        phys_w, phys_h = hdc.GetDeviceCaps(110), hdc.GetDeviceCaps(111)  # PHYSICALWIDTH/HEIGHT
        off_x, off_y = hdc.GetDeviceCaps(112), hdc.GetDeviceCaps(113)    # PHYSICALOFFSETX/Y
    finally:
        hdc.DeleteDC()
    w, h = int(4 * dpx), int(6 * dpy)
    shrink = min(1.0, area_w / w, area_h / h)
    w, h = int(w * shrink), int(h * shrink)
    x, y = (area_w - w) // 2, (area_h - h) // 2

    images = []
    aa = pymupdf.TOOLS.show_aa_level()
    pymupdf.TOOLS.set_aa_level(0)        # hard edges: crisp barcodes on thermal heads
    try:
        for page in doc:
            # render to exactly the device pixel grid (e.g. 812 x 1218 at 203 dpi)
            mat = pymupdf.Matrix(w / page.rect.width, h / page.rect.height)
            pix = page.get_pixmap(matrix=mat, colorspace=pymupdf.csGRAY, alpha=False)
            img = Image.frombytes("L", (pix.width, pix.height), pix.samples)
            images.append(img.point(lambda v: 255 if v > 160 else 0, mode="1").convert("RGB"))
    finally:
        pymupdf.TOOLS.set_aa_level(aa["graphics"])
    form = getattr(devmode, "FormName", "") or ""
    return {"printer": printer, "devmode": devmode, "images": images,
            "dpi": (dpx, dpy), "area": (area_w, area_h), "phys": (phys_w, phys_h),
            "offset": (off_x, off_y), "place": (x, y, w, h), "shrink": shrink, "form": form}


def send_print(job, title):
    """Send the bitmaps from prepare_print() - the very same pixels the preview showed."""
    from PIL import ImageWin
    hdc, _ = _printer_dc(job["printer"], job["devmode"])
    x, y, _w, _h = job["place"]
    try:
        hdc.StartDoc(title)
        for img in job["images"]:
            hdc.StartPage()
            ImageWin.Dib(img).draw(hdc.GetHandleOutput(), (x, y, x + img.width, y + img.height))
            hdc.EndPage()
        hdc.EndDoc()
    finally:
        hdc.DeleteDC()


def describe_state(st):
    """Short text + colour for a printer_state() result."""
    if st is None:
        return "status unknown", "gray"
    n = len(st["jobs"])
    waiting = f", {n} job{'s' if n != 1 else ''} waiting" if n else ""
    if st["offline"]:
        return "PRINTER OFFLINE" + waiting, "#c00000"
    if st["problems"]:
        return "Printer: " + ", ".join(st["problems"]) + waiting, "#c06000"
    return "Printer ready" + waiting, ("#c06000" if n else "#007a00")


# ---------------------------------------------------------------- GUI
HANDLE = 7          # px: how close to an edge counts as grabbing it
CURSORS = {"l": "sb_h_double_arrow", "r": "sb_h_double_arrow",
           "t": "sb_v_double_arrow", "b": "sb_v_double_arrow",
           "lt": "size_nw_se", "rb": "size_nw_se", "rt": "size_ne_sw", "lb": "size_ne_sw",
           "move": "fleur", "": "crosshair"}


class App(tk.Tk):
    def __init__(self, path=None):
        super().__init__()
        self.title("Label 4x6")
        ico = os.path.join(os.path.dirname(os.path.abspath(__file__)), "label4x6.ico")
        if os.path.exists(ico):
            try:
                self.iconbitmap(default=ico)
            except tk.TclError:
                pass
        self.last_dir = os.path.join(os.path.expanduser("~"), "Downloads")
        self._pstate = None          # latest printer status from the background check
        self._pchecking = False
        self.src = None
        self.src_path = None
        self.out = None
        self.devmode = None
        self.crops = {}          # page number -> user-chosen Rect (PDF points)
        self.regions = []        # detected ink blocks on the preview page
        self.zoom = 1.0
        self.drag = None
        self._imgs = []

        bar = ttk.Frame(self, padding=6)
        bar.pack(fill="x")
        ttk.Button(bar, text="Open PDF…", command=self.open_pdf).pack(side="left")

        ttk.Label(bar, text="  Page:").pack(side="left")
        self.page_var = tk.StringVar()
        self.page_cb = ttk.Combobox(bar, textvariable=self.page_var, width=10, state="readonly")
        self.page_cb.pack(side="left")
        self.page_cb.bind("<<ComboboxSelected>>", lambda e: self.refresh(new_page=True))

        ttk.Label(bar, text="  Rotate:").pack(side="left")
        self.rot_var = tk.StringVar(value="Auto")
        cb = ttk.Combobox(bar, textvariable=self.rot_var, width=6, state="readonly",
                          values=["Auto", "0", "90", "180", "270"])
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        ttk.Button(bar, text="↻ Turn", width=7, command=self.turn).pack(side="left", padx=2)

        self.fill_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text="Enlarge to fill", variable=self.fill_var,
                        command=self.refresh).pack(side="left", padx=8)

        ttk.Button(bar, text="Auto crop", command=self.reset_crop).pack(side="left")
        ttk.Button(bar, text="Whole page ink", command=self.all_ink).pack(side="left", padx=2)

        # previews
        mid = ttk.Frame(self, padding=6)
        mid.pack(fill="both", expand=True)
        left = ttk.LabelFrame(
            mid, text="Original — red = what prints. Drag edges/corners to adjust, "
                      "drag inside to move, drag outside to draw new, click a blue box to pick it")
        left.pack(side="left", fill="both", expand=True, padx=4)
        right = ttk.LabelFrame(mid, text="4 x 6 output")
        right.pack(side="left", fill="both", expand=True, padx=4)
        self.cv = tk.Canvas(left, highlightthickness=0, cursor="crosshair")
        self.cv.pack(padx=6, pady=6)
        self.cv.bind("<Motion>", self.on_motion)
        self.cv.bind("<ButtonPress-1>", self.on_press)
        self.cv.bind("<B1-Motion>", self.on_drag)
        self.cv.bind("<ButtonRelease-1>", self.on_release)
        self.out_lbl = ttk.Label(right, anchor="center")
        self.out_lbl.pack(fill="both", expand=True, padx=6, pady=6)

        # bottom: printer + actions
        bot = ttk.Frame(self, padding=6)
        bot.pack(fill="x")
        ttk.Label(bot, text="Printer:").pack(side="left")
        printers, default = list_printers()
        self.printer_var = tk.StringVar(value=default)
        pcb = ttk.Combobox(bot, textvariable=self.printer_var, values=printers,
                           width=34, state="readonly")
        pcb.pack(side="left", padx=4)
        pcb.bind("<<ComboboxSelected>>", lambda e: setattr(self, "devmode", None))
        ttk.Button(bot, text="Properties…", command=self.props).pack(side="left")
        self.pstate_lbl = tk.Label(bot, text="", font=("Segoe UI", 9, "bold"))
        self.pstate_lbl.pack(side="left", padx=10)
        ttk.Button(bot, text="Print…", command=self.do_print).pack(side="right")
        ttk.Button(bot, text="Save 4x6 PDF…", command=self.save).pack(side="right", padx=4)

        self.status = tk.StringVar(value="Open a PDF to begin.")
        ttk.Label(self, textvariable=self.status, relief="sunken",
                  anchor="w", padding=3).pack(fill="x", side="bottom")

        if path:
            self.load(path)
        self.poll_printer()

    def poll_printer(self):
        """Keep the printer status next to the printer box up to date. The Windows
        query runs in a background thread so a slow driver never freezes the window."""
        name = self.printer_var.get()
        if name and not self._pchecking:
            self._pchecking = True

            def work():
                try:
                    st = printer_state(name)
                except Exception:
                    st = None
                self._pstate = (name, st)
                self._pchecking = False
            threading.Thread(target=work, daemon=True).start()
        got = self._pstate
        if got and got[0] == name:
            text, colour = describe_state(got[1])
        else:
            text, colour = ("checking…", "gray") if name else ("no printer", "gray")
        self.pstate_lbl.configure(text="● " + text, fg=colour)
        self.after(1000, self.poll_printer)

    # -- helpers
    def page_nums(self):
        sel = self.page_var.get()
        if sel == "All pages":
            return list(range(len(self.src)))
        return [int(sel.split()[-1]) - 1]

    def preview_page(self):
        return self.page_nums()[0]

    def current_crop(self):
        pno = self.preview_page()
        return self.crops.get(pno) or auto_crop(self.src[pno])

    @staticmethod
    def to_photo(page, height, draw_rect=None):
        if draw_rect is not None:
            # draw on a throwaway copy so the source doc stays untouched
            tmp = pymupdf.open()
            tmp.insert_pdf(page.parent, from_page=page.number, to_page=page.number)
            page = tmp[0]
            page.draw_rect(draw_rect, color=(1, 0, 0), width=2, dashes="[6 4] 0")
        zoom = height / page.rect.height
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom))
        return tk.PhotoImage(data=pix.tobytes("png"))

    # -- crop canvas
    def draw_source(self):
        """Render the preview page onto the canvas (only when the page changes)."""
        page = self.src[self.preview_page()]
        self.zoom = PREVIEW_H / page.rect.height
        pix = page.get_pixmap(matrix=pymupdf.Matrix(self.zoom, self.zoom))
        self._src_img = tk.PhotoImage(data=pix.tobytes("png"))
        self.cv.configure(width=pix.width, height=pix.height)
        self.cv.delete("all")
        self.cv.create_image(0, 0, image=self._src_img, anchor="nw")
        # only offer blocks that are a meaningful size
        ink = ink_bbox(page)
        regs = ink_regions(page) if ink else []
        self.regions = [r for r in regs if r.get_area() >= 0.05 * ink.get_area()] if ink else []
        if len(self.regions) < 2:
            self.regions = []
        self.draw_overlay()

    def draw_overlay(self, rect=None):
        z = self.zoom
        self.cv.delete("overlay")
        for r in self.regions:
            self.cv.create_rectangle(r.x0 * z, r.y0 * z, r.x1 * z, r.y1 * z, outline="#2a7fff",
                                     dash=(3, 3), width=1, tags="overlay")
        r = rect or self.current_crop()
        if r is None:
            return
        x0, y0, x1, y1 = r.x0 * z, r.y0 * z, r.x1 * z, r.y1 * z
        # dim everything outside the crop
        W, H = int(self.cv["width"]), int(self.cv["height"])
        for box in ((0, 0, W, y0), (0, y1, W, H), (0, y0, x0, y1), (x1, y0, W, y1)):
            self.cv.create_rectangle(*box, fill="gray", stipple="gray50", width=0, tags="overlay")
        self.cv.create_rectangle(x0, y0, x1, y1, outline="red", width=2, tags="overlay")
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        for hx, hy in ((x0, y0), (x1, y0), (x0, y1), (x1, y1),
                       (mx, y0), (mx, y1), (x0, my), (x1, my)):
            self.cv.create_rectangle(hx - 4, hy - 4, hx + 4, hy + 4, fill="red",
                                     outline="white", tags="overlay")

    def hit(self, x, y):
        """Which part of the crop box is under canvas point x, y."""
        r = self.current_crop()
        if r is None:
            return ""
        z = self.zoom
        x0, y0, x1, y1 = r.x0 * z, r.y0 * z, r.x1 * z, r.y1 * z
        inside_x = x0 - HANDLE <= x <= x1 + HANDLE
        inside_y = y0 - HANDLE <= y <= y1 + HANDLE
        h = ""
        if inside_y and abs(x - x0) <= HANDLE:
            h += "l"
        elif inside_y and abs(x - x1) <= HANDLE:
            h += "r"
        if inside_x and abs(y - y0) <= HANDLE:
            h += "t"
        elif inside_x and abs(y - y1) <= HANDLE:
            h += "b"
        if not h and x0 < x < x1 and y0 < y < y1:
            h = "move"
        return h

    def on_motion(self, e):
        if self.src and not self.drag:
            self.cv.configure(cursor=CURSORS.get(self.hit(e.x, e.y), "crosshair"))

    def on_press(self, e):
        if not self.src:
            return
        self.drag = {"mode": self.hit(e.x, e.y), "x": e.x, "y": e.y,
                     "start": pymupdf.Rect(self.current_crop() or (0, 0, 0, 0)),
                     "rect": None}

    def on_drag(self, e):
        d = self.drag
        if not d:
            return
        page_r = self.src[self.preview_page()].rect
        z = self.zoom
        dx, dy = (e.x - d["x"]) / z, (e.y - d["y"]) / z
        px = min(max(e.x / z, page_r.x0), page_r.x1)
        py = min(max(e.y / z, page_r.y0), page_r.y1)
        s = d["start"]
        m = d["mode"]
        if m == "move":
            dx = min(max(dx, page_r.x0 - s.x0), page_r.x1 - s.x1)
            dy = min(max(dy, page_r.y0 - s.y0), page_r.y1 - s.y1)
            r = pymupdf.Rect(s.x0 + dx, s.y0 + dy, s.x1 + dx, s.y1 + dy)
        elif m:
            r = pymupdf.Rect(s)
            if "l" in m:
                r.x0 = px
            if "r" in m:
                r.x1 = px
            if "t" in m:
                r.y0 = py
            if "b" in m:
                r.y1 = py
        else:
            if abs(e.x - d["x"]) < 4 and abs(e.y - d["y"]) < 4:
                return
            ax = min(max(d["x"] / z, page_r.x0), page_r.x1)
            ay = min(max(d["y"] / z, page_r.y0), page_r.y1)
            r = pymupdf.Rect(ax, ay, px, py)
        r.normalize()
        d["rect"] = r
        self.draw_overlay(r)
        self.status.set(f"crop {r.width / PT:.2f} x {r.height / PT:.2f} in")

    def on_release(self, e):
        d, self.drag = self.drag, None
        if not d:
            return
        pno = self.preview_page()
        r = d["rect"]
        if r is None:
            # a click, not a drag: pick the smallest detected block under the pointer
            if d["mode"] in ("", "move"):
                p = pymupdf.Point(e.x / self.zoom, e.y / self.zoom)
                hits = [g for g in self.regions if p in g]
                if hits:
                    self.crops[pno] = min(hits, key=lambda g: g.get_area())
                    self.refresh()
            return
        if r.width < 10 or r.height < 10:      # too small to be a label: ignore
            self.draw_overlay()
            return
        self.crops[pno] = r
        self.refresh()

    # -- actions
    def open_pdf(self):
        p = filedialog.askopenfilename(
            initialdir=self.last_dir if os.path.isdir(self.last_dir) else None,
            filetypes=[("PDF", "*.pdf"), ("All", "*.*")])
        if p:
            self.load(p)

    def load(self, path):
        try:
            self.src = pymupdf.open(path)
        except Exception as e:
            messagebox.showerror("Open failed", str(e))
            return
        self.src_path = path
        self.last_dir = os.path.dirname(os.path.abspath(path))
        self.crops = {}
        self.title(f"Label 4x6 - {os.path.basename(path)}")
        vals = [f"Page {i + 1}" for i in range(len(self.src))]
        if len(self.src) > 1:
            vals.append("All pages")
        self.page_cb["values"] = vals
        self.page_var.set(vals[0])
        self.refresh(new_page=True)

    def reset_crop(self):
        if self.src:
            self.crops.pop(self.preview_page(), None)
            self.refresh()

    def all_ink(self):
        if self.src:
            bb = ink_bbox(self.src[self.preview_page()])
            if bb:
                self.crops[self.preview_page()] = bb
                self.refresh()

    def turn(self):
        if not self.src:
            return
        cur = self.rot_var.get()
        if cur == "Auto":
            crop = self.current_crop()
            cur = detect_rotation(self.src[self.preview_page()], crop) if crop else 0
        self.rot_var.set(str((int(cur) + 90) % 360))
        self.refresh()

    def refresh(self, new_page=False):
        if not self.src:
            return
        rot = None if self.rot_var.get() == "Auto" else int(self.rot_var.get())
        self.out, info = build_4x6(self.src, self.page_nums(), rot,
                                   self.fill_var.get(), 0.06, self.crops)
        if new_page:
            self.draw_source()
        else:
            self.draw_overlay()
        self._imgs = []
        if len(self.out):
            self._imgs.append(self.to_photo(self.out[0], PREVIEW_H, self.out[0].rect))
            self.out_lbl.configure(image=self._imgs[0])
        else:
            self.out_lbl.configure(image="")
        self.status.set("   |   ".join(info))

    def save(self):
        if not self.out or not len(self.out):
            return
        d = os.path.dirname(self.src_path)
        stem = os.path.splitext(os.path.basename(self.src_path))[0]
        suggested = os.path.basename(next_version(os.path.join(d, f"{stem} 4x6")))
        p = filedialog.asksaveasfilename(initialdir=d, initialfile=suggested,
                                         defaultextension=".pdf",
                                         filetypes=[("PDF", "*.pdf")])
        if p:
            self.out.save(p)
            self.status.set(f"Saved {p}")

    def props(self):
        name = self.printer_var.get()
        if not name:
            return
        try:
            dm = printer_properties(self.winfo_id(), name, self.devmode)
            if dm is not None:
                self.devmode = dm
        except Exception as e:
            messagebox.showerror("Printer", str(e))

    def do_print(self):
        if not self.out or not len(self.out):
            return
        name = self.printer_var.get()
        if not name:
            messagebox.showerror("Print", "No printer selected (is pywin32 installed?)")
            return
        try:
            job = prepare_print(self.out, name, self.devmode)
        except Exception as e:
            messagebox.showerror("Print failed", f"Could not set up {name}:\n{e}")
            return
        PrintPreview(self, job, os.path.basename(self.src_path))


class PrintPreview(tk.Toplevel):
    """Shows the exact bitmap(s) that will go to the printer, where they land on
    the paper, and live printer status. Nothing prints until Print is pressed."""
    VIEW_H = 640

    def __init__(self, app, job, title):
        super().__init__(app)
        self.app, self.job, self.doc_title = app, job, title
        self.idx = 0
        self.title(f"Print preview - {job['printer']}")
        self.transient(app)
        self.resizable(False, False)

        self.banner = tk.Label(self, text="", font=("Segoe UI", 11, "bold"),
                               fg="white", padx=10, pady=6, anchor="w", justify="left")
        self.banner.pack(fill="x")

        body = ttk.Frame(self, padding=8)
        body.pack(fill="both", expand=True)
        left = ttk.Frame(body)
        left.pack(side="left")
        self.cv = tk.Canvas(left, bg="#808080", highlightthickness=0)
        self.cv.pack()
        nav = ttk.Frame(left)
        nav.pack(fill="x", pady=4)
        self.prev_btn = ttk.Button(nav, text="◀", width=3, command=lambda: self.show(-1))
        self.prev_btn.pack(side="left")
        self.page_lbl = ttk.Label(nav, text="")
        self.page_lbl.pack(side="left", padx=6)
        self.next_btn = ttk.Button(nav, text="▶", width=3, command=lambda: self.show(1))
        self.next_btn.pack(side="left")
        self.zoom_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(nav, text="Magnify (actual printer dots)", variable=self.zoom_var,
                        command=lambda: self.show(0)).pack(side="right")

        right = ttk.Frame(body, padding=(12, 0, 0, 0))
        right.pack(side="left", fill="y")
        dpx, dpy = job["dpi"]
        aw, ah = job["area"]
        pw, ph = job["phys"]
        x, y, w, h = job["place"]
        lines = [
            ("Printer", job["printer"]),
            ("Paper (driver)", f"{job['form'] or '?'}  {pw / dpx:.2f} x {ph / dpy:.2f} in"),
            ("Printable area", f"{aw / dpx:.2f} x {ah / dpy:.2f} in  ({aw} x {ah} dots)"),
            ("Resolution", f"{dpx} x {dpy} dpi"),
            ("Label prints at", f"{w / dpx:.2f} x {h / dpy:.2f} in  ({w} x {h} dots)"),
            ("Scale", "100%" if job["shrink"] >= 1 else f"{job['shrink'] * 100:.0f}%  (shrunk to fit)"),
            ("Pages", str(len(job["images"]))),
        ]
        for i, (k, v) in enumerate(lines):
            ttk.Label(right, text=k + ":", font=("Segoe UI", 9, "bold")).grid(row=i, column=0, sticky="nw", pady=1)
            ttk.Label(right, text=v, wraplength=260).grid(row=i, column=1, sticky="nw", padx=6, pady=1)
        warn = []
        if job["shrink"] < 1:
            warn.append("The driver's paper is smaller than 4x6, so the label is shrunk. "
                        "Set paper to 4x6 in Properties… for full size.")
        if pw > 4.3 * dpx or ph > 6.3 * dpy:
            warn.append("The driver's paper is larger than 4x6 - check the paper size in Properties….")
        r = len(lines)
        if warn:
            ttk.Label(right, text="\n".join(warn), foreground="#c06000", wraplength=380,
                      justify="left").grid(row=r, column=0, columnspan=2, sticky="w", pady=(8, 0))
            r += 1
        ttk.Label(right, text="Grey = outside the paper; dashed blue = edge of printable area.\n"
                              "The black & white image is exactly what is sent.",
                  foreground="#555", justify="left").grid(row=r, column=0, columnspan=2, sticky="w", pady=(8, 0))
        r += 1
        self.jobs_lbl = ttk.Label(right, text="", justify="left", wraplength=380)
        self.jobs_lbl.grid(row=r, column=0, columnspan=2, sticky="w", pady=(12, 0))
        r += 1
        self.del_btn = ttk.Button(right, text="Delete waiting jobs", command=self.delete_waiting)
        self.del_btn.grid(row=r, column=0, columnspan=2, sticky="w", pady=4)

        btns = ttk.Frame(self, padding=8)
        btns.pack(fill="x")
        self.print_btn = ttk.Button(btns, text="Print", command=self.do_send)
        self.print_btn.pack(side="right")
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="right", padx=6)
        self.bind("<Escape>", lambda e: self.destroy())

        self.pstate = None
        self.show(0)
        self.poll()
        self.grab_set()
        self.print_btn.focus_set()

    def show(self, step):
        from PIL import Image, ImageTk
        n = len(self.job["images"])
        self.idx = max(0, min(n - 1, self.idx + step))
        self.page_lbl.configure(text=f"Page {self.idx + 1} of {n}")
        self.prev_btn.state(["!disabled" if self.idx > 0 else "disabled"])
        self.next_btn.state(["!disabled" if self.idx < n - 1 else "disabled"])

        # build the whole sheet as the printer sees it, in printer dots
        pw, ph = self.job["phys"]
        ox, oy = self.job["offset"]
        aw, ah = self.job["area"]
        x, y, w, h = self.job["place"]
        pw, ph = max(pw, ox + aw), max(ph, oy + ah)
        sheet = Image.new("RGB", (pw, ph), "white")
        sheet.paste(self.job["images"][self.idx], (ox + x, oy + y))
        if self.zoom_var.get():
            # 2 screen px per printer dot, centred crop of the sheet
            vw, vh = 560, self.VIEW_H
            cx, cy = pw // 2, ph // 2
            box = (cx - vw // 4, cy - vh // 4, cx + vw // 4, cy + vh // 4)
            view = sheet.crop(box).resize((vw, vh), Image.NEAREST)
            s, shift = 2.0, (-box[0], -box[1])
        else:
            s = self.VIEW_H / ph
            view = sheet.resize((max(1, int(pw * s)), self.VIEW_H), Image.LANCZOS)
            shift = (0, 0)
        self._img = ImageTk.PhotoImage(view)
        self.cv.configure(width=view.width, height=view.height)
        self.cv.delete("all")
        self.cv.create_image(0, 0, image=self._img, anchor="nw")
        ax0, ay0 = (ox + shift[0]) * s, (oy + shift[1]) * s
        self.cv.create_rectangle(ax0, ay0, ax0 + aw * s, ay0 + ah * s,
                                 outline="#2a7fff", dash=(4, 3))

    def destroy(self):
        if getattr(self, "_after", None):
            self.after_cancel(self._after)
            self._after = None
        super().destroy()

    def poll(self):
        if not getattr(self, "_checking", False):
            self._checking = True

            def work():
                try:
                    self._result = ("ok", printer_state(self.job["printer"]))
                except Exception as e:
                    self._result = ("err", e)
                self._checking = False
            threading.Thread(target=work, daemon=True).start()
        res = getattr(self, "_result", None)
        if res is None:
            self.banner.configure(text="Checking printer…", bg="gray")
        elif res[0] == "err":
            self.pstate = None
            self.banner.configure(text=f"Cannot read printer status: {res[1]}", bg="gray")
        else:
            self.pstate = res[1]
            st = self.pstate
            if st["offline"]:
                self.banner.configure(
                    bg="#c00000",
                    text="PRINTER OFFLINE - is it switched on and plugged in?\n"
                         "If you print now, the job waits in the Windows queue and prints "
                         "when the printer comes on.")
                self.print_btn.configure(text="Print anyway (queue it)")
            elif st["problems"]:
                self.banner.configure(bg="#c06000",
                                      text="Printer problem: " + ", ".join(st["problems"]))
                self.print_btn.configure(text="Print anyway")
            else:
                self.banner.configure(bg="#007a00", text="Printer ready")
                self.print_btn.configure(text="Print")
            jobs = st["jobs"]
            if jobs:
                lst = "\n".join(f"  • {d}  ({t.astimezone():%b %d %I:%M %p})" for _i, d, t in jobs[:6])
                self.jobs_lbl.configure(
                    foreground="#c06000",
                    text=f"{len(jobs)} job(s) already waiting - these will ALSO print:\n{lst}")
                self.del_btn.grid()
            else:
                self.jobs_lbl.configure(foreground="#555", text="No jobs waiting in the queue.")
                self.del_btn.grid_remove()
        self._after = self.after(500, self.poll)

    def delete_waiting(self):
        if not self.pstate or not self.pstate["jobs"]:
            return
        n = len(self.pstate["jobs"])
        if not messagebox.askyesno("Delete jobs", f"Delete {n} waiting job(s) from "
                                   f"{self.job['printer']}?", parent=self):
            return
        try:
            delete_jobs(self.job["printer"], [j[0] for j in self.pstate["jobs"]])
        except Exception as e:
            messagebox.showerror("Delete jobs", f"Could not delete: {e}", parent=self)

    def do_send(self):
        try:
            send_print(self.job, self.doc_title)
        except Exception as e:
            messagebox.showerror("Print failed", str(e), parent=self)
            return
        msg = f"Sent {len(self.job['images'])} page(s) to {self.job['printer']}"
        if self.job["shrink"] < 1:
            msg += f"  (shrunk to {self.job['shrink'] * 100:.0f}% to fit printable area)"
        if self.pstate and self.pstate["offline"]:
            msg += "  - printer OFFLINE: job is waiting in the queue"
        self.app.status.set(msg)
        self.destroy()


if __name__ == "__main__":
    try:   # own taskbar button + icon instead of grouping under Python
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Label4x6.App")
    except Exception:
        pass
    App(sys.argv[1] if len(sys.argv) > 1 else None).mainloop()
