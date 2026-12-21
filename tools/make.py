#!/usr/bin/env python3
"""Генератор для каталога коробок.

Из boxes.json делает:
  k/<номер>/index.html          — страница коробки (короткий адрес, он зашит в QR)
  labels/<номер>_100x100.pdf    — бирка на коробку: QR, номер, название, главные позиции
  labels/<номер>_58x58.pdf      — малая бирка: QR и номер (рулон 58×58)
  labels/<номер>_50x50.pdf      — малая бирка: QR и номер
  labels/<номер>_*_203dpi.zpl   — то же для Zebra напрямую (картинкой, шрифты принтера не нужны)
  labels/all_<размер>.pdf — все бирки одним файлом

Запуск из любого места:  python3 tools/make.py [--dpi 203|300] [--no-zpl]
Нужно: pip install reportlab segno pillow; для ZPL — pdftoppm (poppler-utils).
"""
import argparse
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import segno
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / 'tools' / 'fonts'
LABELS = ROOT / 'labels'

pdfmetrics.registerFont(TTFont('PT-Bold', str(FONTS / 'PT_Sans-Web-Bold.ttf')))
pdfmetrics.registerFont(TTFont('PTN', str(FONTS / 'PT_Sans-Narrow-Web-Regular.ttf')))
pdfmetrics.registerFont(TTFont('PTN-Bold', str(FONTS / 'PT_Sans-Narrow-Web-Bold.ttf')))
CAP = 0.70   # высота заглавной у PT Sans, доля кегля
PT = 25.4 / 72  # мм в пункте

ID_RE = re.compile(r'^K-\d{3,4}$')

STUB = """<!DOCTYPE html>
<html lang="ru" data-root="../../" data-page="box" data-box="{id}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>{id} · {title} — Инструменты</title>
<link rel="stylesheet" href="../../assets/style.css">
</head>
<body>
<main id="app"><p class="loading">Загрузка…</p></main>
<script src="../../assets/app.js"></script>
</body>
</html>
"""


# ---------- данные ----------
def load():
    data = json.loads((ROOT / 'boxes.json').read_text(encoding='utf-8'))
    seen = set()
    for b in data['boxes']:
        if not ID_RE.match(b['id']):
            sys.exit(f"Номер {b['id']!r}: нужен вид K-001 (латинская K)")
        if b['id'] in seen:
            sys.exit(f"Номер {b['id']} повторяется")
        seen.add(b['id'])
        for it in b.get('items', []):
            if not it.get('name'):
                sys.exit(f"{b['id']}: позиция без названия")
    return data


def box_url(site, box_id):
    return site.rstrip('/') + '/k/' + box_id + '/'


def write_stubs(data):
    for b in data['boxes']:
        d = ROOT / 'k' / b['id']
        d.mkdir(parents=True, exist_ok=True)
        (d / 'index.html').write_text(
            STUB.format(id=b['id'], title=html.escape(b.get('title', ''))), encoding='utf-8')


# ---------- рисование ----------
def width(text, font, size):
    return pdfmetrics.stringWidth(text, font, size) * PT  # мм


def fit_size(text, font, max_w, max_pt):
    return min(max_pt, max_w / width(text, font, 1))


def ellipsize(text, font, size, max_w):
    if width(text, font, size) <= max_w:
        return text
    while text and width(text + '…', font, size) > max_w:
        text = text[:-1]
    return text.rstrip(' ,.;—-') + '…'


def wrap(text, font, size, max_w):
    lines, cur = [], ''
    for w in text.split():
        t = (cur + ' ' + w).strip()
        if width(t, font, size) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


class Label:
    """Холст в миллиметрах, начало координат — левый верхний угол."""

    def __init__(self, c, h):
        self.c, self.h = c, h

    def text(self, x, y_base, s, font, size, align='left'):
        self.c.setFont(font, size)
        X, Y = x * mm, (self.h - y_base) * mm
        if align == 'right':
            self.c.drawRightString(X, Y, s)
        elif align == 'center':
            self.c.drawCentredString(X, Y, s)
        else:
            self.c.drawString(X, Y, s)

    def line(self, x1, y, x2, w):
        self.c.setLineWidth(w * mm)
        self.c.line(x1 * mm, (self.h - y) * mm, x2 * mm, (self.h - y) * mm)

    def qr(self, x, y, matrix, module):
        p = self.c.beginPath()
        for r, row in enumerate(matrix):
            c0 = None
            for col, v in enumerate(list(row) + [0]):
                if v and c0 is None:
                    c0 = col
                elif not v and c0 is not None:
                    p.rect((x + c0 * module) * mm, (self.h - y - (r + 1) * module) * mm,
                           (col - c0) * module * mm, module * mm)
                    c0 = None
        self.c.drawPath(p, stroke=0, fill=1)


def qr_matrix(url):
    q = segno.make(url, error='m', micro=False)
    return [list(row) for row in q.matrix], q.designator


def module_mm(n, max_mm, dpi=203):
    """Размер модуля QR — целое число точек принтера, чтобы квадратики были ровные."""
    dot = 25.4 / dpi
    return max(1, int(max_mm / (n * dot))) * dot


def label_items(b):
    items = b.get('items', [])
    main = [it for it in items if it.get('main')] or items
    rows = 6
    if len(items) > len(main[:rows]) or len(main) > rows:
        shown = main[:rows - 1]
        rest = len(items) - len(shown)
        return shown, rest
    return main[:rows], 0


def draw_100(c, b, url, dpi):
    W = H = 100.0
    M = 5.0
    L = Label(c, H)
    mat, _ = qr_matrix(url)
    mod = module_mm(len(mat), 42, dpi)
    q = len(mat) * mod
    L.qr(M, M, mat, mod)

    # справа от QR: номер, название, дата
    rx = M + q + 4
    rw = W - M - rx
    size = fit_size(b['id'], 'PT-Bold', rw, 60)
    y_num = M + size * PT * CAP
    L.text(rx, y_num, b['id'], 'PT-Bold', size)

    date = b.get('updated', '')
    y_date = M + q
    if date:
        L.text(rx, y_date, date, 'PTN', 8)
    top, bottom = y_num + 2.5, (y_date - 3.5 if date else M + q)
    title = b.get('title', '')
    for tsize in (15, 14, 13, 12, 11, 10, 9):
        lead = tsize * PT * 1.12
        lines = wrap(title, 'PTN-Bold', tsize, rw)
        if len(lines) * lead <= bottom - top + 0.5:
            break
    max_lines = max(1, int((bottom - top + 0.5) // lead))
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = ellipsize(lines[-1] + ' …', 'PTN-Bold', tsize, rw)
    for i, s in enumerate(lines):
        L.text(rx, top + tsize * PT * CAP + i * lead, s, 'PTN-Bold', tsize)

    # разделитель и главные позиции
    y_sep = M + q + 2.5
    L.line(M, y_sep, W - M, 0.4)
    shown, rest = label_items(b)
    y0, y1 = y_sep + 2.5, H - M
    pitch = (y1 - y0) / 6
    fs = 16
    for i, it in enumerate(shown):
        yb = y0 + i * pitch + pitch * 0.72
        qty = it.get('qty', '')
        qw = width(qty, 'PTN-Bold', fs) if qty else 0
        name = ellipsize('• ' + it['name'], 'PTN', fs, W - 2 * M - qw - (3 if qty else 0))
        L.text(M, yb, name, 'PTN', fs)
        if qty:
            L.text(W - M, yb, qty, 'PTN-Bold', fs, 'right')
    if rest:
        yb = y0 + len(shown) * pitch + pitch * 0.72
        L.text(M, yb, f'+ ещё {rest} — полный список по QR', 'PTN', fs - 2)


def draw_small(side):
    """Малая бирка: QR и номер. 50×50 — под полки и мелочь, 58×58 — рулон, что сейчас в Zebra."""
    def draw(c, b, url, dpi):
        W = H = float(side)
        L = Label(c, H)
        mat, _ = qr_matrix(url)
        mod = module_mm(len(mat), side * 0.68, dpi)
        q = len(mat) * mod
        top = side * 0.07
        L.qr((W - q) / 2, top, mat, mod)
        y_base = H - side * 0.07
        cap_max = y_base - (top + q + side * 0.05)
        size = min(fit_size(b['id'], 'PT-Bold', W - side * 0.16, 90), cap_max / CAP / PT)
        L.text(W / 2, y_base, b['id'], 'PT-Bold', size, 'center')
    return draw


SIZES = {'100x100': (100, draw_100), '58x58': (58, draw_small(58)), '50x50': (50, draw_small(50))}


def make_pdf(path, boxes, site, kind, dpi):
    side, draw = SIZES[kind]
    c = canvas.Canvas(str(path), pagesize=(side * mm, side * mm), pageCompression=1, invariant=1)
    c.setTitle(f'Бирки {kind} мм')
    c.setAuthor('Каталог инструментов')
    for b in boxes:
        draw(c, b, box_url(site, b['id']), dpi)
        c.showPage()
    c.save()


def make_zpl(pdf, zpl, dpi):
    """PDF -> монохромная картинка в точках принтера -> ^GFA. Шрифты принтера не нужны."""
    from PIL import Image
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / 'p'
        subprocess.run(['pdftoppm', '-r', str(dpi), '-gray', '-aa', 'no', '-aaVector', 'no',
                        '-singlefile', str(pdf), str(out)], check=True)
        img = Image.open(str(out) + '.pgm').convert('L')
    bw = img.point(lambda v: 255 if v < 128 else 0).convert('1')  # бит 1 = чёрная точка
    w, h = bw.size
    bpr = (w + 7) // 8
    data = bw.tobytes()
    total = bpr * h
    # данные одной строкой: так надёжнее для любых прошивок
    zpl.write_text(
        '^XA\n^PW{w}\n^LL{h}\n^LH0,0\n^FO0,0^GFA,{t},{t},{b},{d}^FS\n^PQ1\n^XZ\n'.format(
            w=w, h=h, t=total, b=bpr, d=data.hex().upper()),
        encoding='ascii')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dpi', type=int, default=203, help='разрешение Zebra: 203 или 300 (для ZPL и сетки QR)')
    ap.add_argument('--no-zpl', action='store_true', help='не делать ZPL')
    a = ap.parse_args()

    data = load()
    site = data['site']
    boxes = sorted(data['boxes'], key=lambda b: b['id'])
    write_stubs(data)
    LABELS.mkdir(exist_ok=True)
    zpl = not a.no_zpl and shutil.which('pdftoppm')
    for b in boxes:
        for kind in SIZES:
            pdf = LABELS / f"{b['id']}_{kind}.pdf"
            make_pdf(pdf, [b], site, kind, a.dpi)
            if zpl:
                make_zpl(pdf, LABELS / f"{b['id']}_{kind}_{a.dpi}dpi.zpl", a.dpi)
    for kind in SIZES:
        make_pdf(LABELS / f'all_{kind}.pdf', boxes, site, kind, a.dpi)
    mat, ver = qr_matrix(box_url(site, boxes[0]['id'])) if boxes else (None, '')
    print(f'Коробок: {len(boxes)}. QR {ver}. Готово: k/, labels/' + ('' if zpl else ' (без ZPL)'))


if __name__ == '__main__':
    main()
