#!/usr/bin/env python3
"""verify_fill.py — 校验补符号产物：容器头零残余、ZIP 完整、覆盖数、符号/汉字尺寸比，并出对照样张 SVG。

用法:
  python tools/verify_fill.py --spec dist/spec.json --dir dist --report dist/verify.md
"""
import io
import json
import os
import statistics
import struct
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from backfill_build import PREVIEW_CP, find_zip_offset, is_cjk  # noqa: E402
from gen_report import MATH_CP  # noqa: E402

FONT_DIR = r"C:\Program Files (x86)\kdraw(x64)\gcodeFonts"

LINES = [
    "√2 ≈ 1.414  ∠A = 30°  ∓0.5",
    "x² + H₂O  x₁ + x₂ = 3  ½ + ¼",
    "∀ε ∃δ  A ∈ B  A ⊆ C  x ∉ A",
    "∫f(x)dx  ∑a  ∏r  ∂u/∂x  ∇φ",
    "α β γ θ λ μ σ φ ω  Δ Σ Π Φ Ψ Ω",
    "A ∩ B = ∅  ∴ x = 1  ∵ y > 0",
    "测得 √2 ≈ 1.414  ∠A = 30°  x² = 4",
]


def parse_payload(raw):
    if len(raw) < 10:
        return None
    cnt = struct.unpack_from(">H", raw, 4)[0]
    if cnt % 2 or 6 + cnt * 4 + 4 > len(raw):
        return None
    floats = struct.unpack_from(f">{cnt}f", raw, 6)
    n = struct.unpack_from(">I", raw, 6 + cnt * 4)[0]
    flags = raw[10 + cnt * 4:10 + cnt * 4 + n]
    if len(flags) != n or n != cnt // 2:
        return None
    return [(floats[i], floats[i + 1]) for i in range(0, cnt, 2)], flags


def load(path):
    data = open(path, "rb").read()
    off = find_zip_offset(data)
    z = zipfile.ZipFile(io.BytesIO(data[off:]))
    raw = {int(n): z.read(n) for n in z.namelist() if n.isdigit()}
    views = {}
    for cp, r in raw.items():
        v = parse_payload(r)
        if v and v[0]:
            views[cp] = v
    return data, off, raw, views


def header_info(data, expect_zip):
    assert data[8:13] == b"enjoy", "容器头不是明文"
    off = 13
    n = struct.unpack_from(">I", data, off)[0]
    off += 4
    ss = []
    for _ in range(n):
        L = struct.unpack_from(">H", data, off)[0]
        off += 2
        ss.append(data[off:off + L].decode("utf-8", "replace"))
        off += L
    x_ref, u1, cnt, u2 = struct.unpack_from(">HHHH", data, off)
    off += 8
    nprev = struct.unpack_from(">I", data, off)[0]
    off += 4
    prev = []
    for _ in range(nprev):
        cp = struct.unpack_from(">H", data, off)[0]
        nfl = struct.unpack_from(">I", data, off + 2)[0]
        npts = struct.unpack_from(">I", data, off + 6 + nfl * 4)[0]
        off += 6 + nfl * 4 + 4 + npts
        prev.append(cp)
    return {"strings": ss, "x": x_ref, "count": cnt, "nprev": nprev, "prev": prev,
            "residue": expect_zip - off}


def bbox(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return max(xs) - min(xs), max(ys) - min(ys), (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2


def hanzi_h(views, exclude):
    hs = [bbox(p)[1] for cp, (p, _) in views.items()
          if 0x4E00 <= cp <= 0x9FFF and cp not in exclude and len(p) >= 4]
    return statistics.median(hs), len(hs)


def segs_of(view):
    """(点列表, flags) → 按 0x00 切段，每段是一条实际笔画。"""
    pts, flags = view
    segs, cur = [], []
    for p, f in zip(pts, flags):
        if f == 0 and cur:
            segs.append(cur)
            cur = []
        cur.append(p)
    if cur:
        segs.append(cur)
    return segs


def svg_text(G, text, x0, base_y, advance=500.0, scale=0.16, missing=None):
    """在 (x0, base_y) 起按字格步进摆一行；base_y 是基线屏幕坐标。"""
    body = []
    for ci, ch in enumerate(text):
        cp = ord(ch)
        xc = x0 + ci * advance * scale
        view = G.get(cp)
        if not view:
            if cp == 0x20:
                continue
            if missing is not None:
                missing.append(ch)
            body.append(f'<rect x="{xc + 20 * scale:.1f}" y="{base_y - 420 * scale:.1f}" '
                        f'width="{advance * 0.6 * scale:.1f}" height="{430 * scale:.1f}" '
                        f'fill="none" stroke="#dd2222" stroke-width="1.4"/>')
            continue
        for seg in segs_of(view):
            pts = " ".join(f"{xc + x * scale:.1f},{base_y + y * scale:.1f}" for x, y in seg)
            body.append(f'<polyline points="{pts}" fill="none" stroke="#111111" '
                        f'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>')
    return body


def main():
    args = sys.argv[1:]
    spec_path = args[args.index("--spec") + 1]
    base = args[args.index("--dir") + 1]
    specs = json.load(open(spec_path, encoding="utf-8"))
    report = []

    for spec in specs:
        tgt = os.path.join(FONT_DIR, spec["target"])
        out = os.path.join(base, spec["out"])
        tdata, toff, traw, tviews = load(tgt)
        odata, ooff, oraw, oviews = load(out)
        info = header_info(odata, ooff)
        with zipfile.ZipFile(out) as z:
            bad = z.testzip()
        mh, nh = hanzi_h(tviews, set())
        oh, _ = hanzi_h(oviews, set())
        math_ratio = statistics.median(
            bbox(oviews[cp][0])[1] / oh for cp in MATH_CP if cp in oviews and len(oviews[cp][0]) > 1)
        # 目标原有符号（未补的）与汉字的高度比，作为该库自己的基准
        own_math = [cp for cp in MATH_CP if cp in tviews and len(tviews[cp][0]) > 1]
        own_ratio = (statistics.median(bbox(tviews[cp][0])[1] / mh for cp in own_math)
                     if own_math else None)
        added = sorted(set(oraw) - set(traw))
        kept_same = all(oraw[cp] == traw[cp] for cp in traw)
        cjk_added = [cp for cp in added if is_cjk(cp)]
        math_cov = sum(1 for cp in MATH_CP if cp in oraw)
        row = {
            "target": spec["target"], "out": spec["out"], "name": info["strings"][0],
            "x": spec["x"], "x_in_header": info["x"],
            "count": info["count"], "zip_entries": len(oraw),
            "residue": info["residue"], "testzip_bad": bad,
            "added": len(added), "cjk_added": len(cjk_added),
            "math_cov": f"{math_cov}/96",
            "orig_bytes_kept": kept_same,
            "sym_over_hanzi": round(math_ratio, 3),
            "own_sym_over_hanzi": round(own_ratio, 3) if own_ratio else None,
            "nprev": info["nprev"],
        }
        report.append(row)
        print(f"== {spec['out']}")
        print(f"   名字={row['name']} X={row['x']}(头内 {row['x_in_header']}) "
              f"字符数={row['count']} ZIP条目={row['zip_entries']}")
        print(f"   头零残余={row['residue']==0} (残余 {row['residue']}B) 预览={row['nprev']} 条 "
              f"testzip={'OK' if bad is None else bad}")
        print(f"   数学符号 {row['math_cov']}  新增 {row['added']} 条，其中汉字 {row['cjk_added']} 条")
        print(f"   原有条目字节未变={kept_same}")
        print(f"   符号/汉字高度比: 本产物 {row['sym_over_hanzi']}，该库原有符号 {row['own_sym_over_hanzi']}")

        # 对照样张：上半原版，下半补符号后
        adv, sc = 500.0, 0.16
        line_h = 620
        pad = 30
        maxlen = max(len(s) for s in LINES)
        W = pad * 2 + maxlen * adv * sc
        H = pad * 2 + (len(LINES) * 2 + 2) * line_h * sc
        body = [f'<rect width="100%" height="100%" fill="white"/>']
        y = pad
        miss_o, miss_f = [], []
        for label, G, miss in ((f'{spec["target"]}（原版）', tviews, miss_o),
                               (f'{spec["out"]}（补符号后，红框=原版缺字处）', oviews, miss_f)):
            body.append(f'<text x="{pad}" y="{y + 13}" font-size="13" fill="#666">{label}</text>')
            y += 20
            for t in LINES:
                body += svg_text(G, t, pad, y + 450 * sc, adv, sc, miss)
                y += line_h * sc
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W:.0f}" height="{y + pad:.0f}" '
               f'viewBox="0 0 {W:.0f} {y + pad:.0f}">' + "".join(body) + "</svg>")
        svg_path = os.path.join(base, f'sample_{os.path.splitext(spec["out"])[0]}.svg')
        open(svg_path, "w", encoding="utf-8").write(svg)
        print(f"   样张 {svg_path}  原版缺字 {len(miss_o)} 处: {''.join(dict.fromkeys(miss_o))}")
        print(f"        补后缺字 {len(miss_f)} 处: {''.join(dict.fromkeys(miss_f))}")

    if "--report" in args:
        rp = args[args.index("--report") + 1]
        json.dump(report, open(rp.replace(".md", ".json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        with open(rp, "w", encoding="utf-8") as f:
            f.write("# 补符号产物校验\n\n")
            f.write("| 产物 | 名字 | X | 条目 | 新增 | 数学符号 | 头零残余 | ZIP | 符号/汉字高 | 原有符号基准 |\n")
            f.write("|---|---|---:|---:|---:|---|---|---|---:|---:|\n")
            for r in report:
                f.write(f"| `{r['out']}` | {r['name']} | {r['x']} | {r['zip_entries']} | "
                        f"{r['added']} | {r['math_cov']} | {r['residue'] == 0} | "
                        f"{'OK' if r['testzip_bad'] is None else r['testzip_bad']} | "
                        f"{r['sym_over_hanzi']} | {r['own_sym_over_hanzi']} |\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
