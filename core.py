"""DN Splitter engine: read the red Delivery Note No from each PDF page,
then save every page as a JPG named after that number.

No GUI code here, so this file can be tested or used from the command line:
    python core.py input.pdf [output_folder]
"""
from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pymupdf

# Where the "Delivery Note No" value sits, as fractions of the page (x0, y0, x1, y1).
DEFAULT_SETTINGS = {
    "number_box": [0.53, 0.19, 0.90, 0.225],
    "wide_box": [0.45, 0.15, 0.97, 0.28],   # tried if the first box finds nothing
    "digits": 6,
    "prefix": "",                            # optional: flag numbers not starting with this
    "version": 2,
    "dpi": 150,                              # JPG output resolution
    "jpg_quality": 90,
}

CONFIG_PATH = Path(os.environ.get("APPDATA", Path.home())) / "DNSplitter" / "settings.json"


def load_settings() -> dict:
    s = dict(DEFAULT_SETTINGS)
    try:
        saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if saved.get("version", 1) < 2:         # old builds stored prefix "27" - drop it
            saved.pop("prefix", None)
            saved["version"] = 2
        s.update(saved)
    except Exception:
        pass
    return s


def save_settings(s: dict) -> None:
    try:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(json.dumps(s, indent=2), encoding="utf-8")
    except Exception:
        pass


_ocr = None


def get_ocr():
    """RapidOCR loads its models once (about a second), then is reused."""
    global _ocr
    if _ocr is None:
        import logging
        try:                                    # rapidocr 3.x (Python 3.10 - 3.14)
            from rapidocr import RapidOCR
        except ImportError:                     # older rapidocr_onnxruntime
            from rapidocr_onnxruntime import RapidOCR
        _ocr = RapidOCR()
        logging.getLogger("RapidOCR").setLevel(logging.WARNING)
    return _ocr


def _ocr_lines(img):
    """[(text, score), ...] from either rapidocr API."""
    res = get_ocr()(img)
    if hasattr(res, "txts"):                    # rapidocr 3.x
        return list(zip(res.txts or (), res.scores or ()))
    lines = res[0] if isinstance(res, tuple) else res
    return [(t, c) for _b, t, c in (lines or [])]


@dataclass
class PageResult:
    pdf: str
    page: int                 # 1-based
    number: str               # what OCR read ("" if nothing)
    confidence: float
    crop_png: bytes           # picture of the number box, for the review screen
    status: str = "ok"        # ok | check | duplicate | missing
    note: str = ""
    extra: dict = field(default_factory=dict)


def _clip(page: pymupdf.Page, box) -> pymupdf.Rect:
    r = page.rect
    return pymupdf.Rect(r.x0 + box[0] * r.width, r.y0 + box[1] * r.height,
                        r.x0 + box[2] * r.width, r.y0 + box[3] * r.height)


def _render(page, box, dpi):
    pix = page.get_pixmap(clip=_clip(page, box), dpi=dpi)
    arr = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[..., :3]
    return pix, arr


def _read_digits(arr: np.ndarray, digits: int, prefix: str = ""):
    """Return (number, confidence) for the best run of exactly `digits` digits.
    If a prefix is set, a number starting with it wins a tie; otherwise only confidence counts."""
    pad = 40
    img = np.full((arr.shape[0] + 2 * pad, arr.shape[1] + 2 * pad, 3), 255, np.uint8)
    img[pad:-pad, pad:-pad] = arr[..., ::-1]          # RGB -> BGR, white margin helps detection
    best = ("", 0.0)
    for text, conf in _ocr_lines(img):
        for m in re.findall(rf"(?<!\d)\d{{{digits}}}(?!\d)", text.replace(" ", "")):
            score = float(conf) + (1.0 if prefix and m.startswith(prefix) else 0.0)
            if score > best[1]:
                best = (m, score)
    num, score = best
    return num, (score - 1.0 if prefix and num.startswith(prefix) else score) if num else 0.0


def scan_pdf(path: str, settings: dict | None = None, progress=None) -> list[PageResult]:
    """OCR the number box on every page. progress(done, total) is called per page."""
    s = settings or load_settings()
    out = []
    with pymupdf.open(path) as doc:
        total = len(doc)
        for i, page in enumerate(doc):
            box, wide, num, conf = s["number_box"], False, "", 0.0
            for dpi in (200, 150, 300):                   # OCR detection is size-sensitive
                _, arr = _render(page, box, dpi)
                num, conf = _read_digits(arr, s["digits"], s.get("prefix", ""))
                if num:
                    break
            if not num:                                   # scan shifted? look wider
                _, arr2 = _render(page, s["wide_box"], 200)
                num, conf = _read_digits(arr2, s["digits"], s.get("prefix", ""))
                box, wide = s["wide_box"], True
            thumb = page.get_pixmap(clip=_clip(page, box), dpi=110)
            out.append(PageResult(path, i + 1, num, conf, thumb.tobytes("png"), extra={"wide": wide, "ocr": num}))
            if progress:
                progress(i + 1, total)
    validate(out, s)
    return out


def validate(results: list[PageResult], settings: dict | None = None) -> None:
    """Set status on each result. Call again after the user edits numbers."""
    s = settings or load_settings()
    seen: dict[str, int] = {}
    for r in results:
        r.number = r.number.strip()
        if r.number:
            seen[r.number] = seen.get(r.number, 0) + 1
    for r in results:
        n = r.number
        if not n:
            r.status, r.note = "missing", "Number not found - type it in"
        elif seen[n] > 1:
            r.status, r.note = "duplicate", "Same number on another page"
        elif not (n.isdigit() and len(n) == s["digits"]):
            r.status, r.note = "check", f"Should be {s['digits']} digits"
        elif s.get("prefix") and not n.startswith(s["prefix"]):
            r.status, r.note = "check", f"Doesn't start with {s['prefix']}"
        elif r.extra.get("wide") and n == r.extra.get("ocr", n):
            r.status, r.note = "check", "Found outside the usual box"
        elif r.confidence < 0.80:
            r.status, r.note = "check", "Low OCR confidence"
        else:
            r.status, r.note = "ok", ""


def safe_name(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .") or "page"


def export(results: list[PageResult], out_dir: str, settings: dict | None = None,
           progress=None) -> list[str]:
    """Render each page to <number>.jpg in out_dir. Never overwrites: adds _2, _3 ..."""
    s = settings or load_settings()
    os.makedirs(out_dir, exist_ok=True)
    written, docs = [], {}
    try:
        for k, r in enumerate(results):
            doc = docs.get(r.pdf) or docs.setdefault(r.pdf, pymupdf.open(r.pdf))
            base = safe_name(r.number) if r.number else f"{Path(r.pdf).stem}_page{r.page:02d}"
            target, n = os.path.join(out_dir, base + ".jpg"), 2
            while os.path.exists(target):
                target, n = os.path.join(out_dir, f"{base}_{n}.jpg"), n + 1
            pix = doc[r.page - 1].get_pixmap(dpi=int(s["dpi"]))
            pix.save(target, output="jpg", jpg_quality=int(s["jpg_quality"]))
            written.append(target)
            if progress:
                progress(k + 1, len(results))
    finally:
        for d in docs.values():
            d.close()
    return written


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: python core.py input.pdf [output_folder]")
    pdf = sys.argv[1]
    res = scan_pdf(pdf)
    for r in res:
        print(f"page {r.page:3d}  {r.number or '------'}  {r.confidence:.2f}  {r.status} {r.note}")
    if len(sys.argv) > 2:
        print(len(export(res, sys.argv[2])), "files written")
