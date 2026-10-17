#!/usr/bin/env python3
"""glyph_compose2.py — 第二批：把原本借自如果梦万国库的符号，改用陈继世自己的笔画重建。

第一批量（上下标/分数/∃∀∂∓∼∈⊆∉∅∛∇）见 glyph_compose.py。
本批涵盖：希腊字母、几何符号、微积分与求和、集合与逻辑、箭头、相似全等类。

零件取自本字库实测（笔画结构）：
  `-` 一横 165x13      `+` 横 158x16 + 竖 8x187（可拆）      `/` 单向斜线 105x340（约 73°）
  `S` 一竖弯 137x286   `0` 一圈 133x205    `o` 小圈 101x173    `。` 点 66x62
  `u` 155x198  `n` 170x215  `p` 116x323（含下垂竖）  `e` `w` `y`  `α` 240x239  `≈` 两波
  `A` 是连写一笔（腿拆不开），所以三角/箭头一律用斜线拼，不用 A。
"""
import io
import math
import os
import struct
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from backfill_build import find_zip_offset  # noqa: E402
from glyph_compose import (bbox, center, load, merge, mirror_x, mirror_y,  # noqa: E402
                           put, rotate180, scale_about, translate)

FONT_DIR = os.environ.get("KFONT_DIR", r"C:\Program Files (x86)\kdraw(x64)\gcodeFonts")
SRC = os.path.join(FONT_DIR, "陈继世6_kvenjoy_1.gfont")
HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.join(HERE, "..", "dist", "陈继世6+符号V3_kvenjoy_1.gfont")
OUT = os.path.join(HERE, "..", "dist", "陈继世6+符号V4_kvenjoy_1.gfont")

T = load(SRC)


# ---------------- 基础 ----------------
def S(cp):
    """取自己字库里的笔画（深拷贝）"""
    return [[list(p) for p in s] for s in T[cp]]


def h_of(segs):
    b = bbox(segs)
    return b[3] - b[1]


def w_of(segs):
    b = bbox(segs)
    return b[2] - b[0]


def sized(segs, h=None, w=None, squish=1.0):
    """等比缩放到指定高度/宽度；squish 再乘一次水平方向（用来改斜线倾角）"""
    s = (h / max(h_of(segs), 1e-6)) if h is not None else (w / max(w_of(segs), 1e-6))
    out = scale_about(segs, s)
    if squish != 1.0:
        cx = center(out)[0]
        out = [[(cx + (x - cx) * squish, y) for x, y in st] for st in out]
    return out


def most_v(segs):
    return max(segs, key=lambda s: h_of([s]) / max(w_of([s]), 1e-6))


def bar(w, cx=0.0, cy=0.0, cp=0x2D):
    """横画（取自己的短横）"""
    return put(sized(S(cp), w=w), cx, cy)


def vbar(h, cx=0.0, cy=0.0):
    """竖画（取 + 的竖笔）"""
    return put(sized([most_v(S(0x2B))], h=h), cx, cy)


def steep(h, angle_squish=1.0, cx=0.0, cy=0.0):
    """陡斜线（/ 方向，左下到右上）"""
    return put(sized(S(0x2F), h=h, squish=angle_squish), cx, cy)


def steep_b(h, angle_squish=1.0, cx=0.0, cy=0.0):
    """陡斜线（\\ 方向）"""
    return put(mirror_x(sized(S(0x2F), h=h, squish=angle_squish)), cx, cy)


def flat(direction="left", h=200.0, cx=0.0, cy=0.0):
    """平缓斜线（人的撇，约 47°）；direction=left 为撇（右上到左下）"""
    s = [sized([min(S(0x4EBA), key=lambda t: center([t])[1])], h=h)]
    return put(s if direction == "left" else mirror_x(s), cx, cy)


def circle(h, cx=0.0, cy=0.0):
    return put(sized(S(0x30), h=h), cx, cy)


def dot(d, cx=0.0, cy=0.0):
    return put(sized(S(0x3002), h=d), cx, cy)


def rot90(segs):
    """绕自身中心旋转 90°（(x,y)->(-y,x)）"""
    cx, cy = center(segs)
    return [[(cx - (y - cy), cy + (x - cx)) for x, y in st] for st in segs]


def _extreme_point(segs, top=True):
    """取最高（top）或最低端点"""
    pts = [p for s in segs for p in s]
    return min(pts, key=lambda p: p[1]) if top else max(pts, key=lambda p: p[1])


def pin(segs, x, y, top=True):
    """把笔画的一端（最高点或最低点）钉到 (x, y)——用来让两条斜臂共顶点"""
    px, py = _extreme_point(segs, top)
    return translate(segs, x - px, y - py)


def stretch_x(segs, f):
    return [[(x * f, y) for x, y in s] for s in segs]


def squash_x(segs, f, anchor="top"):
    """绕指定端的 x 压缩水平方向（改斜线倾角），锚点不动——用来把「捺」改陡而保持顶端交叉"""
    px, _ = _extreme_point(segs, top=(anchor == "top"))
    return [[(px + (x - px) * f, y) for x, y in s] for s in segs]


def arm(h, dx, left=True):
    """一条斜臂：从顶点 (0,0) 出发，高 h、横向跨度 dx 落到左下或右下"""
    base = sized(S(0x2F), h=h)
    base = stretch_x(base, max(dx, 1.0) / max(w_of(base), 1e-6))
    if left:
        base = mirror_x(base)
    return pin(base, 0, 0)


def v_shape(h, spread, ytop=0.0, left_h=None):
    """Λ：左右两条斜臂共用顶点；left_h 可让左臂短一些（λ 用）"""
    dx = spread / 2
    a = arm(h if left_h is None else left_h, dx, left=True)
    b = arm(h, dx, left=False)
    return pin(merge(a, b), 0, ytop), pin(a, 0, ytop), pin(b, 0, ytop)


def vee(size, angle_squish=1.6):
    """V 形（顶点在下）：两条斜线，左臂 \\ 右臂 /"""
    k = 0.26 * size
    left = translate(steep_b(size, angle_squish), -k, 0)
    right = translate(steep(size, angle_squish), k, 0)
    return merge(left, right)


def tri(h, up=True, spread=None):
    """三角形 = 两条斜臂共用顶点 + 底横"""
    spread = spread if spread is not None else h * 0.78
    g, _, _ = v_shape(h, spread)
    g = merge(g, bar(w_of(g) * 1.02, 0, bbox(g)[3]))
    g = put(g, 0, -0.44 * h)
    return g if up else mirror_y(g)


def arrow_head(size, cx, cy, direction, angle_squish=1.6):
    """箭头头部：V 形再转到指定朝向"""
    g = vee(size, angle_squish)
    if direction == "down":
        pass
    elif direction == "up":
        g = mirror_y(g)
    elif direction == "left":
        g = rot90(g)
    else:
        g = mirror_x(rot90(g))
    return put(g, cx, cy)


def main():
    base_bytes = open(BASE, "rb").read()
    boff = find_zip_offset(base_bytes)
    z = zipfile.ZipFile(io.BytesIO(base_bytes[boff:]))
    entries = {int(n): z.read(n) for n in z.namelist() if n.isdigit()}

    R = {}
    hc = h_of(S(0x45))      # 大写字母高度（E = 269）

    # ===== 几何 =====
    # ∠ = 底横 + 约 55° 斜线，斜线**底端**落在横画左端，向上偏右（/ 方向）
    base = bar(w=1.00 * hc, cx=0, cy=-0.13 * hc)
    bb = bbox(base)
    ray = sized(S(0x2F), h=1.02 * hc)
    ray = stretch_x(ray, (1.02 * hc / math.tan(math.radians(55))) / max(w_of(ray), 1e-6))
    ray = pin(ray, bb[0] + 2, bb[3] - 2, top=False)      # 钉住斜线的下端（左下）
    R[0x2220] = merge(base, ray)

    # ⊥ = 竖 + 底部横
    v = vbar(h=1.28 * hc, cx=-0.08 * hc, cy=-0.28 * hc)
    R[0x22A5] = merge(v, bar(w=0.86 * hc, cx=0.02 * hc, cy=bbox(v)[3]))

    # ∥ = 两条竖
    R[0x2225] = merge(vbar(h=1.15 * hc, cx=-0.17 * hc, cy=-0.10 * hc),
                      vbar(h=1.15 * hc, cx=0.17 * hc, cy=-0.10 * hc))

    # △ ▽ Λ Δ ○ ∇（都靠共顶点斜臂，不再从 A 取腿）
    R[0x25B3] = tri(h=hc)                        # △
    R[0x25BD] = tri(h=hc, up=False)              # ▽
    R[0x2207] = mirror_y(R[0x25B3])              # ∇
    R[0x25CB] = put(circle(0.92 * hc), 0, -0.50 * hc)          # ○
    lam = pin(v_shape(hc, 0.80 * hc)[0], 0, -0.44 * hc)
    R[0x039B] = lam                              # Λ
    R[0x0394] = merge(lam, bar(w=w_of(lam) * 1.0, cx=0, cy=bbox(lam)[3] + 2))   # Δ

    # ===== 微积分 / 求和 =====
    # ∫ = 自己的 f 去掉那一横，再拉长压窄（f 的弯画自带上下钩，比 S 像积分号）
    fst = sorted(S(0x66), key=lambda s: h_of([s]), reverse=True)
    integral = sized([fst[0]], h=1.60 * hc, squish=0.66)
    R[0x222B] = put(integral, 0, -0.34 * hc)
    ib = bbox(R[0x222B])
    R[0x222E] = merge(R[0x222B], circle(0.30 * (ib[3] - ib[1]), cx=-0.02 * hc,
                                        cy=(ib[1] + ib[3]) / 2))                # ∮
    # ∑ = 自己的 >（中腰拐点朝右）+ 上下横。> 两臂端头钉在横左端、横伸到顶点正上方，都不留缝
    ytop, ybot = -1.42 * hc, -0.16 * hc
    mid = pin(sized(mirror_x(S(0x3C)), h=ybot - ytop), 0, ytop, top=True)
    mb = bbox(mid)
    cxm, wsum = (mb[0] + mb[2]) / 2, mb[2] - mb[0]
    R[0x2211] = put(merge(bar(w=wsum, cx=cxm, cy=ytop),
                          bar(w=wsum, cx=cxm, cy=ybot), mid), 0, (ytop + ybot) / 2)
    # ∏ = 上横 + 两条竖
    yt, yb = -1.40 * hc, -0.12 * hc
    R[0x220F] = merge(bar(w=0.72 * hc, cx=0, cy=yt),
                      vbar(yt - yb, -0.28 * hc, (yt + yb) / 2),
                      vbar(yt - yb, 0.28 * hc, (yt + yb) / 2))

    # ===== 集合与逻辑 =====
    R[0x2229] = put(mirror_y(sized(S(0x75), h=0.86 * hc)), 0, -0.36 * hc)      # ∩ ← u 翻转
    R[0x222A] = put(sized(S(0x75), h=0.86 * hc), 0, -0.36 * hc)                # ∪ ← u
    d = 0.075 * hc
    R[0x2234] = merge(dot(d, -0.30 * hc, -1.02 * hc), dot(d, 0.30 * hc, -1.02 * hc),
                      dot(d, 0, -0.30 * hc))                                   # ∴
    R[0x2235] = merge(dot(d, 0, -1.02 * hc), dot(d, -0.30 * hc, -0.30 * hc),
                      dot(d, 0.30 * hc, -0.30 * hc))                           # ∵

    # ===== 希腊字母 =====
    R[0x03B8] = merge(put(sized(S(0x30), h=1.12 * hc), 0, -0.48 * hc),
                      bar(w=0.50 * hc, cx=0, cy=-0.56 * hc))                   # θ
    R[0x0398] = merge(put(sized(S(0x4F), h=1.10 * hc), 0, -0.48 * hc),
                      bar(w=0.56 * hc, cx=0, cy=-0.56 * hc))                   # Θ
    R[0x03C6] = merge(put(sized(S(0x6F), h=0.74 * hc), 0, -0.50 * hc),
                      vbar(1.05 * hc, 0, -0.48 * hc))                          # φ
    R[0x03A6] = merge(put(sized(S(0x4F), h=1.00 * hc), 0, -0.50 * hc),
                      vbar(1.20 * hc, 0, -0.50 * hc))                          # Φ
    R[0x03C3] = merge(put(sized(S(0x6F), h=0.62 * hc), -0.07 * hc, -0.34 * hc),
                      bar(w=0.40 * hc, cx=0.24 * hc, cy=-0.62 * hc))           # σ
    R[0x03B4] = merge(put(sized(S(0x6F), h=0.48 * hc), -0.05 * hc, -0.12 * hc),
                      steep(0.95 * hc, angle_squish=1.5, cx=0.09 * hc, cy=-0.82 * hc))  # δ
    # λ = 汉字「入」：短撇 + 长捺。整体缩放保留顶端两笔的交叉（出头），只把捺改陡
    ru = sized(S(0x5165), h=1.16 * hc)
    pie = min(ru, key=lambda s: w_of([s]))       # 撇
    na = max(ru, key=lambda s: w_of([s]))        # 捺
    na = squash_x([na], 0.62, "top")[0]          # 绕顶端压缩，顶端交叉不动
    R[0x03BB] = put([pie, na], 0, -0.55 * hc)
    u = put(sized(S(0x75), h=0.86 * hc), 0, -0.40 * hc)
    R[0x03BC] = merge(u, vbar(0.62 * hc, bbox(u)[0] + 0.03 * hc, bbox(u)[3] - 0.10 * hc))  # μ
    n = put(sized(S(0x6E), h=0.86 * hc), 0, -0.40 * hc)
    R[0x03B7] = merge(n, vbar(0.66 * hc, bbox(n)[2] - 0.02 * hc, bbox(n)[3] - 0.12 * hc))  # η
    R[0x03C1] = put(sized(S(0x70), h=1.02 * hc), 0, -0.44 * hc)                # ρ ← p
    R[0x03B5] = put(sized(S(0x65), h=0.72 * hc), 0, -0.34 * hc)                # ε ← e
    R[0x03C9] = put(sized(S(0x77), h=0.64 * hc), 0, -0.32 * hc)                # ω ← w
    R[0x03A8] = merge(put(sized(S(0x75), h=0.62 * hc), 0, -0.70 * hc),
                      vbar(1.22 * hc, 0, -0.46 * hc))                          # Ψ
    R[0x0393] = merge(bar(0.62 * hc, 0.02 * hc, -1.02 * hc),
                      vbar(0.95 * hc, -0.28 * hc, -0.54 * hc))                 # Γ
    R[0x03A0] = merge(bar(0.72 * hc, 0, -1.02 * hc),
                      vbar(0.98 * hc, -0.28 * hc, -0.52 * hc),
                      vbar(0.98 * hc, 0.28 * hc, -0.52 * hc))                  # Π
    ytop2, ybot2 = -1.02 * hc, -0.08 * hc
    in2 = pin(sized(mirror_x(S(0x3C)), h=ybot2 - ytop2), 0, ytop2, top=True)  # > 而非 <
    b2 = bbox(in2)
    cx2, w2 = (b2[0] + b2[2]) / 2, b2[2] - b2[0]
    R[0x03A3] = put(merge(bar(w2, cx2, ytop2), bar(w2, cx2, ybot2), in2),
                    0, (ytop2 + ybot2) / 2)                                   # Σ

    # ===== 相似 / 全等 / 恒等 =====
    waves = sorted(S(0x2248), key=lambda s: bbox([s])[1])
    top_wave = [waves[0]]
    R[0x223C] = put(sized(top_wave, w=0.72 * hc), 0, -0.60 * hc)               # ∼
    R[0x223D] = mirror_x(R[0x223C])                                            # ∽
    R[0x2261] = merge(bar(0.72 * hc, 0, -0.86 * hc), bar(0.72 * hc, 0, -0.52 * hc),
                      bar(0.72 * hc, 0, -0.18 * hc))                           # ≡
    R[0x2245] = merge(put(sized(top_wave, w=0.72 * hc), 0, -0.92 * hc),
                      bar(0.72 * hc, 0, -0.52 * hc), bar(0.72 * hc, 0, -0.18 * hc))   # ≅
    R[0x224C] = merge(bar(0.72 * hc, 0, -0.92 * hc), bar(0.72 * hc, 0, -0.58 * hc),
                      put(sized(top_wave, w=0.72 * hc), 0, -0.16 * hc))        # ≌
    R[0x2243] = merge(put(sized(top_wave, w=0.72 * hc), 0, -0.72 * hc),
                      bar(0.72 * hc, 0, -0.24 * hc))                           # ≃
    R[0x2262] = merge(R[0x2261], put(sized(S(0x2F), h=1.18 * hc), 0, -0.52 * hc))   # ≢
    R[0x221D] = put(rot90(sized(S(0x3B1), h=0.54 * hc)), 0, -0.52 * hc)        # ∝ ← α 转 90°

    # ===== 箭头 =====
    eqs = sorted(S(0x3D), key=lambda s: center([s])[1])
    gap = max(center([eqs[1]])[1] - center([eqs[0]])[1], 0.10 * hc)   # 沿用本库等号的双线间距
    ymid = -0.48 * hc
    L = 0.98 * hc

    def head_at(direction, span, tip):
        """造箭头头部并归一到竖向跨度 span；right/left 时 tip 是箭尖 x 坐标，up/down 时是 y 坐标"""
        hd = sized(arrow_head(span * 2.0, 0, 0, direction), h=span)
        b = bbox(hd)
        cy = (b[1] + b[3]) / 2
        cx = (b[0] + b[2]) / 2
        if direction == "right":
            return translate(hd, tip - b[2], ymid - cy)
        if direction == "left":
            return translate(hd, tip - b[0], ymid - cy)
        if direction == "up":
            return translate(hd, -cx, tip - b[1])
        return translate(hd, -cx, tip - b[3])

    tipx = L / 2 + 0.06 * hc                       # 箭尖伸出横线端头
    R[0x2192] = merge(bar(L, 0, ymid), head_at("right", 0.42 * hc, tipx))
    R[0x2190] = merge(bar(L, 0, ymid), head_at("left", 0.42 * hc, -tipx))
    R[0x2191] = merge(vbar(L, 0, ymid), head_at("up", 0.42 * hc, ymid - L / 2 - 0.06 * hc))
    R[0x2193] = merge(vbar(L, 0, ymid), head_at("down", 0.42 * hc, ymid + L / 2 + 0.06 * hc))
    # ↔ = 单横 + 两端箭头
    R[0x2194] = merge(bar(L, 0, ymid),
                      head_at("right", 0.42 * hc, tipx),
                      head_at("left", 0.42 * hc, -tipx))
    # 双线箭头：> 整体落在横线右端之外（臂不穿过横线，见手写样例）
    for cp, both, Ld, hs in ((0x21D2, False, 0.90 * hc, gap * 2.5),
                             (0x21D4, True, 0.72 * hc, gap * 2.0)):
        H0 = put(sized(arrow_head(hs * 2.0, 0, 0, "right"), h=hs), 0, 0)   # 居中在原点、指向右
        hw = w_of(H0)
        yt2, yb2 = ymid - gap / 2, ymid + gap / 2
        xbar = Ld / 2
        right = translate(H0, xbar + 3 + hw / 2, ymid)
        segs = [bar(Ld, 0, yt2), bar(Ld, 0, yb2), right]
        if both:
            segs.append(translate(mirror_x(H0), -(xbar + 3) - hw / 2, ymid))
        R[cp] = put(merge(*segs), 0, ymid)

    # ---------------- 写入 ----------------
    changed = 0
    for cp, segs in R.items():
        flat, flags = [], []
        for s in segs:
            for i, (x, y) in enumerate(s):
                flat += [x, y]
                flags.append(0x00 if i == 0 else 0x01)
        if len(flat) < 8:
            print(f"警告: U+{cp:04X} 点太少，跳过")
            continue
        entries[cp] = (struct.pack(">HHH", cp, 0, len(flat))
                       + struct.pack(f">{len(flat)}f", *flat)
                       + struct.pack(">I", len(flags)) + bytes(flags))
        changed += 1

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zo:
        for cp in sorted(entries):
            zo.writestr(str(cp), entries[cp])
    with open(OUT, "wb") as f:
        f.write(base_bytes[:boff])
        f.write(buf.getvalue())
    print(f"V4: 重建 {changed} 个符号，条目 {len(entries)}，输出 {OUT} ({os.path.getsize(OUT)}B)")


if __name__ == "__main__":
    main()
