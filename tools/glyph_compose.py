#!/usr/bin/env python3
"""glyph_compose.py — 用字库自己的笔画「拼装」缺失符号，生成 v3。

原则：能用自己的笔画拼的，绝不用别人的（风格自洽）；纯几何的（∇）用已有的同形字翻转。

派生族：
  上下标 ⁿ⁰¹²³⁴⁵⁶⁷⁸⁹ / ₀₁₂₃₄₅₆₇₈₉ ← 自己的数字、字母 n（缩放 + 定位）
  分数 ½ ¼ ⅓ ⅔ ← 自己的数字 + 斜杠
  ∃ ← E 水平镜像      ∀ ← A 旋转 180°      ∂ ← 6 上下翻转
  ∓ ← ± 把竖笔下移    ∼ ← ≈ 取上半笔画
  ∈ ⊆ ∉ ← C + 中横 + 斜杠（同一笔画族）
  ∮?      ∛ ← √ + 小 3
  ∅ ← 0 + 斜杠        ∇ ← △ 上下翻转
"""
import io
import os
import struct
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from backfill_build import find_zip_offset, parse_payload  # noqa: E402

FONT_DIR = os.environ.get("KFONT_DIR", r"C:\Program Files (x86)\kdraw(x64)\gcodeFonts")
SRC = os.path.join(FONT_DIR, "陈继世6_kvenjoy_1.gfont")           # 自己的笔画来源
BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                    "dist", "陈继世6+符号_kvenjoy_1.gfont")        # v2（含已借符号）
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                   "dist", "陈继世6+符号V3_kvenjoy_1.gfont")

DIGITS = [0x30 + i for i in range(10)]


# ---------- 基础几何 ----------
def bbox(segs):
    xs = [p[0] for s in segs for p in s]
    ys = [p[1] for s in segs for p in s]
    return min(xs), min(ys), max(xs), max(ys)


def center(segs):
    x0, y0, x1, y1 = bbox(segs)
    return (x0 + x1) / 2, (y0 + y1) / 2


def map_pts(segs, fn):
    return [[fn(x, y) for x, y in s] for s in segs]


def translate(segs, dx, dy):
    return map_pts(segs, lambda x, y: (x + dx, y + dy))


def scale_about(segs, s, cx=None, cy=None):
    if cx is None or cy is None:
        cx, cy = center(segs)
    return map_pts(segs, lambda x, y: (cx + (x - cx) * s, cy + (y - cy) * s))


def mirror_x(segs):
    cx, _ = center(segs)
    return map_pts(segs, lambda x, y: (2 * cx - x, y))


def mirror_y(segs):
    _, cy = center(segs)
    return map_pts(segs, lambda x, y: (x, 2 * cy - y))


def rotate180(segs):
    cx, cy = center(segs)
    return map_pts(segs, lambda x, y: (2 * cx - x, 2 * cy - y))


def put(segs, cx, cy):
    """把字形中心搬到 (cx, cy)"""
    ox, oy = center(segs)
    return translate(segs, cx - ox, cy - oy)


def fit_height(segs, h):
    _, y0, _, y1 = bbox(segs)
    if y1 - y0 < 1e-6:
        return segs
    return scale_about(segs, h / (y1 - y0))


def sel(segs, pred):
    return [s for s in segs if pred(s)]


def sel_top_half(segs):
    _, cy = center(segs)
    return sel(segs, lambda s: (bbox([s])[1] + bbox([s])[3]) / 2 < cy)


def strokes_sorted_by(segs, key):
    return sorted(segs, key=lambda s: key(bbox([s])))


def merge(*groups):
    out = []
    for g in groups:
        out.extend(g)
    return out


def main():
    from backfill_build import PLAIN_FILE_HDR  # noqa: F401

    src = load(SRC)
    base_bytes = open(BASE, "rb").read()
    boff = find_zip_offset(base_bytes)
    bz = zipfile.ZipFile(io.BytesIO(base_bytes[boff:]))
    entries = {int(n): bz.read(n) for n in bz.namelist() if n.isdigit()}

    T = src  # 原始字库笔画

    def own(cp):
        v = T.get(cp)
        if v is None:
            raise KeyError(f"陈继世缺 U+{cp:04X}")
        return [list(s) for s in v]

    # ---- 参考度量：数字 0 的框，作为上下标定位基准 ----
    b0 = bbox(own(0x30))
    W0, H0 = b0[2] - b0[0], b0[3] - b0[1]
    DIGIT_TOP, DIGIT_BOT = b0[1], b0[3]
    print(f"数字0参考框: {W0:.0f}x{H0:.0f}  y[{DIGIT_TOP:.0f},{DIGIT_BOT:.0f}]")

    sub_scale, sup_scale = 0.52, 0.50
    # 上下标是独立字符、占自己的一格，所以必须按「尾随标记」的惯例画在字格左半部，
    # 才能跟上一个字贴合（官方字库里 ° ′ ″ 。、 全是这个画法：陈继世 ° 中心 x=-132、′ -178）。
    sub_cy = -55          # 下沉（基线下沿附近）
    sup_cy = -300         # 上抬（贴着底字头部）
    off_x = -250          # 左置：在 500 步进下，标记正好落在前一个字右缘后面

    recipes = {}

    # ---- 上下标：自己的数字 / n ----
    for i in range(10):
        g = scale_about(own(0x30 + i), sub_scale)
        recipes[0x2080 + i] = put(g, off_x, sub_cy)
    recipes[0x2099] = put(scale_about(own(0x6E), sub_scale), off_x, sub_cy)   # ₙ
    for i in range(10):
        g = scale_about(own(0x30 + i), sup_scale)
        recipes[0x2070 + i] = put(g, off_x, sup_cy)
    recipes[0x207F] = put(scale_about(own(0x6E), sup_scale), off_x, sup_cy)   # ⁿ
    # 常见上标 ¹²³ 也用同一族重建（原来借的是如果梦的）
    for cp, d in ((0x00B9, 1), (0x00B2, 2), (0x00B3, 3)):
        recipes[cp] = put(scale_about(own(0x30 + d), sup_scale), off_x, sup_cy)

    # ---- 分数：数字 + 斜杠 ----
    slash = own(0x2F)
    sx0, sy0, sx1, sy1 = bbox(slash)
    slash_h = sy1 - sy0

    def frac(num_cp, den_cp):
        k = 0.46
        h = k * H0
        num = put(fit_height(own(num_cp), h), -0.34 * H0, DIGIT_TOP + 0.30 * H0)
        den = put(fit_height(own(den_cp), h), 0.34 * H0, DIGIT_BOT - 0.30 * H0)
        sl = fit_height(slash, 1.55 * H0)
        return merge(num, sl, den)

    recipes[0x00BD] = frac(0x31, 0x32)      # ½
    recipes[0x00BC] = frac(0x31, 0x34)      # ¼
    recipes[0x00BE] = frac(0x33, 0x34)      # ¾
    recipes[0x2153] = frac(0x31, 0x33)      # ⅓
    recipes[0x2154] = frac(0x32, 0x33)      # ⅔
    recipes[0x215B] = frac(0x31, 0x38)      # ⅛
    recipes[0x215C] = frac(0x33, 0x38)      # ⅜
    recipes[0x215D] = frac(0x35, 0x38)      # ⅝
    recipes[0x215E] = frac(0x37, 0x38)      # ⅞

    # ---- 字母派生 ----
    recipes[0x2203] = mirror_x(own(0x45))            # ∃ ← E 水平镜像
    recipes[0x2200] = rotate180(own(0x41))           # ∀ ← A 旋转 180°

    # ---- ∂ ← 6 上下翻转（去掉顶部竖钩的多余部分：整体翻转即可）----
    recipes[0x2202] = mirror_y(own(0x36))

    # ---- ∓ ← ± 只挪竖笔 ----
    plus_minus = own(0xB1)
    segs = strokes_sorted_by(plus_minus, lambda b: (b[1] + b[3]) / 2)
    tall = [s for s in segs if (bbox([s])[3] - bbox([s])[1]) > 0.5 * (bbox(plus_minus)[3] - bbox(plus_minus)[1])]
    bars = [s for s in segs if s not in tall]
    if len(bars) >= 2 and tall:
        upper = min(bars, key=lambda s: (bbox([s])[1] + bbox([s])[3]) / 2)
        lower = max(bars, key=lambda s: (bbox([s])[1] + bbox([s])[3]) / 2)
        dy = (bbox([lower])[1] + bbox([lower])[3]) / 2 - (bbox([upper])[1] + bbox([upper])[3]) / 2
        recipes[0x2213] = merge([upper], translate([s for s in tall], 0, dy), [lower])
    else:
        print("警告: ± 结构不符合预期，∓ 跳过")

    # ---- ∼ ← ≈ 取上半 ----
    recipes[0x223C] = sel_top_half(own(0x2248))

    # ---- ∈ ⊆ ∉ 一族：C + 笔 ----
    C = own(0x43)
    cb = bbox(C)
    cw, ch = cb[2] - cb[0], cb[3] - cb[1]

    def bar_like(width, cy):
        """取字库自己的短横（U+002D），缩放成指定宽度，居中放到 cy"""
        g = own(0x2D)
        bb = bbox(g)
        g = scale_about(g, width / max(bb[2] - bb[0], 1))
        return put(g, 0, cy)

    bar = bar_like(cw * 0.95, (cb[1] + cb[3]) / 2)
    under = bar_like(cw * 1.14, cb[3] + 0.17 * ch)
    recipes[0x2208] = merge(C, bar)                       # ∈
    recipes[0x2286] = merge(C, under)                     # ⊆
    sl = fit_height(slash, 1.45 * ch)
    recipes[0x2209] = merge(C, bar, sl)                   # ∉
    recipes[0x2282] = merge(C)                            # ⊂ ← 就是自己的 C
    recipes[0x2283] = mirror_x(merge(C))                  # ⊃ ← C 水平镜像
    recipes[0x2287] = merge(mirror_x(merge(C)), under)    # ⊇ ← 镜像 C + 下横

    # ---- ∅ ← 0 + 斜杠 ----
    zero = own(0x30)
    zb = bbox(zero)
    zw, zh = zb[2] - zb[0], zb[3] - zb[1]
    ds = fit_height(slash, 1.25 * zh)
    db = bbox(ds)
    ds = scale_about(ds, (zh * 1.18) / max(db[3] - db[1], 1))
    recipes[0x2205] = merge(zero, put(ds, 0, (zb[1] + zb[3]) / 2))

    # ---- ∛ ← √ + 小 3 ----
    root = own(0x221A)
    rb = bbox(root)
    rw, rh = rb[2] - rb[0], rb[3] - rb[1]
    three = put(fit_height(own(0x33), 0.40 * rh), rb[0] + 0.30 * rw, rb[1] + 0.24 * rh)
    recipes[0x221B] = merge(root, three)

    # ---- ∇ ← △ 上下翻转（△ 已在 v2 里，坐标已是目标的坐标系）----
    recipes[0x2207] = mirror_y(group_strokes(entries[0x25B3]))

    # ---------- 写入 ----------
    added = 0
    for cp, segs in recipes.items():
        flat, flags = [], []
        for s in segs:
            for i, (x, y) in enumerate(s):
                flat += [x, y]
                flags.append(0x00 if i == 0 else 0x01)
        payload = (struct.pack(">HHH", cp, 0, len(flat))
                   + struct.pack(f">{len(flat)}f", *flat)
                   + struct.pack(">I", len(flags)) + bytes(flags))
        if cp not in entries or entries[cp] != payload:
            added += 1
        entries[cp] = payload

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zo:
        for cp in sorted(entries):
            zo.writestr(str(cp), entries[cp])
    with open(OUT, "wb") as f:
        f.write(base_bytes[:boff])
        f.write(buf.getvalue())
    print(f"v3: 派生/替换 {added} 个符号，条目 {len(entries)}，输出 {OUT} ({os.path.getsize(OUT)}B)")


def group_strokes(raw):
    """把 ZIP 条目拆成笔段列表"""
    pts, flags = parse_payload(raw)
    segs, cur = [], []
    for p, f in zip(pts, flags):
        if f == 0 and cur:
            segs.append(cur)
            cur = []
        cur.append(list(p))
    if cur:
        segs.append(cur)
    return segs


def range_strokes(pts):
    return pts


def load(path):
    d = open(path, "rb").read()
    off = find_zip_offset(d)
    z = zipfile.ZipFile(io.BytesIO(d[off:]))
    out = {}
    for n in z.namelist():
        if not n.isdigit():
            continue
        raw = z.read(n)
        v = parse_payload(raw) if len(raw) >= 10 else None
        if v is None:
            continue
        pts, flags = v
        segs, cur = [], []
        for p, f in zip(pts, flags):
            if f == 0 and cur:
                segs.append(list(cur))
                cur = []
            cur.append(list(p))
        if cur:
            segs.append(list(cur))
        out[int(n)] = segs
    return out


if __name__ == "__main__":
    main()
