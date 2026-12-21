#!/usr/bin/env python3
"""fill_symbols.py — 以「陈继世6加符号」为标准，给任意 gfont 字库补数学符号。

标准来源（捐助库）= 已完成 96/96 的 `陈继世6加符号_kvenjoy_1.gfont`；
只搬**非汉字**条目（白名单区段），汉语区段一律不补，避免中文混进第二种手写风格。

坐标：用两库共有汉字拟合各向同性缩放 s + 平移（中位数，抗离群），
把捐助字形搬进目标坐标系；目标自带的符号一律保留，只追加缺失项。

输出：保留 ZIP 字形数据 + 重建**明文容器头**（名字可自定义、字符数刷新、
X 沿用目标原件解出来的缩放参考值、30 条预览记录取自目标自身字形）。

用法:
  python tools/fill_symbols.py --spec specs.json [--outdir DIR] [--scale S] [--dry-run]
  python tools/fill_symbols.py <目标.gfont> <输出.gfont> [--name 名字] [--x 800] [--author 作者]

specs.json 为列表，每项：{"target": 文件名或绝对路径, "out": 文件名, "name": 显示名,
                          "x": 缩放参考值, "author": 作者, "desc": 描述}
"""
import io
import json
import os
import statistics
import struct
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from backfill_build import (CJK_RANGES, KEEP_RANGES, PLAIN_FILE_HDR, PREVIEW_CP,  # noqa: E402
                            find_zip_offset, in_ranges, is_cjk, parse_payload)

FONT_DIR = os.environ.get("KFONT_DIR", r"C:\Program Files (x86)\kdraw(x64)\gcodeFonts")
DONOR = "陈继世6加符号_kvenjoy_1.gfont"


def load_font(path):
    data = open(path, "rb").read()
    off = find_zip_offset(data)
    if off < 0:
        raise SystemExit(f"找不到 ZIP 起点: {path}")
    z = zipfile.ZipFile(io.BytesIO(data[off:]))
    raw = {int(n): z.read(n) for n in z.namelist() if n.isdigit()}
    views = {}
    for cp, r in raw.items():
        v = parse_payload(r)
        if v and v[0]:
            views[cp] = v
    return {"path": path, "data": data, "zip_off": off, "raw": raw, "views": views}


def metrics(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    return w, h, (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2


def fit_transform(tv, dv, filt, min_pts=4):
    pairs = []
    for cp, (pts, _) in tv.items():
        if cp not in dv or not filt(cp):
            continue
        dpts = dv[cp][0]
        if len(pts) < min_pts or len(dpts) < min_pts:
            continue
        pairs.append((metrics(pts), metrics(dpts)))
    if len(pairs) < 50:
        raise SystemExit(f"共有样本不足（{len(pairs)}），无法标定")
    s = statistics.median((tm[0] * tm[1] / (dm[0] * dm[1])) ** 0.5
                          for tm, dm in pairs if dm[0] > 1 and dm[1] > 1)
    ox = statistics.median(tm[2] - s * dm[2] for tm, dm in pairs)
    oy = statistics.median(tm[3] - s * dm[3] for tm, dm in pairs)
    ratios = sorted(((dm[0] * s) / tm[0]) for tm, dm in pairs if tm[0] > 1)
    return {"s": s, "ox": ox, "oy": oy, "n": len(pairs),
            "ratio_med": statistics.median(ratios),
            "ratio_lo": ratios[int(len(ratios) * 0.05)],
            "ratio_hi": ratios[min(len(ratios) - 1, int(len(ratios) * 0.95))]}


def encode(cp, pts, flags):
    fl = []
    for x, y in pts:
        fl += [x, y]
    return (struct.pack(">HHH", cp, 0, len(fl)) + struct.pack(f">{len(fl)}f", *fl)
            + struct.pack(">I", len(flags)) + bytes(flags))


def build_header(name, author, desc, x_ref, entries):
    hdr = b"enjoy" + struct.pack(">I", 4)
    for s in (name.encode("utf-8"), author.encode("utf-8"), desc.encode("utf-8"), b""):
        hdr += struct.pack(">H", len(s)) + s
    hdr += struct.pack(">H", x_ref) + struct.pack(">H", 0)
    hdr += struct.pack(">H", len(entries)) + struct.pack(">H", 0)
    prev = [cp for cp in PREVIEW_CP if cp in entries]
    hdr += struct.pack(">I", len(prev))
    for cp in prev:
        raw = entries[cp]
        nfl = struct.unpack_from(">H", raw, 4)[0]
        hdr += struct.pack(">H", cp) + struct.pack(">I", nfl) + raw[6:]
    return hdr


def read_plaintext_header(data):
    if data[8:13] != b"enjoy":
        return None
    off = 13
    n = struct.unpack_from(">I", data, off)[0]
    off += 4
    ss = []
    for _ in range(n):
        L = struct.unpack_from(">H", data, off)[0]
        off += 2
        ss.append(data[off:off + L].decode("utf-8", "replace"))
        off += L
    x_ref = struct.unpack_from(">H", data, off)[0]
    return {"strings": ss, "x": x_ref}


def safe_repr(cp):
    if 0xD800 <= cp <= 0xDFFF or cp < 0x20:
        return f"[U+{cp:04X}]"
    return chr(cp)


def main():
    args = sys.argv[1:]
    dry = "--dry-run" in args
    keep_header = "--keep-header" in args   # 变体 A：保留目标原容器头（含密文），只换 ZIP
    outdir = None
    if "--outdir" in args:
        outdir = args[args.index("--outdir") + 1]
    scale_override = None
    if "--scale" in args:
        scale_override = float(args[args.index("--scale") + 1])

    donor_path = DONOR if not os.path.isabs(DONOR) else DONOR
    if "--donor" in args:
        donor_path = args[args.index("--donor") + 1]
    if not os.path.isabs(donor_path):
        donor_path = os.path.join(FONT_DIR, donor_path)
    donor = load_font(donor_path)

    # 标准符号集：捐助库的非汉字条目 ∩ 白名单区段
    std = sorted(cp for cp in donor["raw"]
                 if not is_cjk(cp) and in_ranges(cp, KEEP_RANGES))
    print(f"捐助 {os.path.basename(donor_path)}: {len(donor['raw'])} 条目，"
          f"标准符号集 {len(std)} 项（非汉字，白名单区段）")

    if "--spec" in args:
        spec_path = args[args.index("--spec") + 1]
        specs = json.load(open(spec_path, encoding="utf-8"))
    else:
        specs = [{"target": args[0], "out": args[1],
                  "name": args[args.index("--name") + 1] if "--name" in args else None,
                  "x": int(args[args.index("--x") + 1]) if "--x" in args else 800,
                  "author": args[args.index("--author") + 1] if "--author" in args else "奎享雕刻",
                  "desc": ""}]

    report = []
    for spec in specs:
        tgt_path = spec["target"]
        if not os.path.isabs(tgt_path):
            tgt_path = os.path.join(FONT_DIR, tgt_path)
        tgt = load_font(tgt_path)
        hdr = read_plaintext_header(tgt["data"])
        x_ref = spec.get("x") or (hdr or {}).get("x")
        name = spec.get("name") or os.path.splitext(os.path.basename(tgt_path))[0]
        author = spec.get("author") or ((hdr or {}).get("strings") or ["", "奎享雕刻"])[1]
        desc = spec.get("desc") or ""

        fit = fit_transform(tgt["views"], donor["views"], is_cjk)
        s = scale_override if scale_override is not None else fit["s"]
        if scale_override is not None:
            pairs = [(metrics(tgt["views"][cp][0]), metrics(donor["views"][cp][0]))
                     for cp in tgt["views"] if cp in donor["views"] and is_cjk(cp)
                     and len(tgt["views"][cp][0]) >= 4 and len(donor["views"][cp][0]) >= 4]
            fit["ox"] = statistics.median(tm[2] - s * dm[2] for tm, dm in pairs)
            fit["oy"] = statistics.median(tm[3] - s * dm[3] for tm, dm in pairs)
        ox, oy = fit["ox"], fit["oy"]

        entries = dict(tgt["raw"])
        added, skipped = [], []
        for cp in std:
            if cp in entries:
                continue
            v = donor["views"].get(cp)
            if not v or not v[0]:
                skipped.append(cp)
                continue
            pts, flags = v
            entries[cp] = encode(cp, [(x * s + ox, y * s + oy) for x, y in pts], flags)
            added.append(cp)

        assert all(not is_cjk(cp) for cp in added), "汉语区段被误补"

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zo:
            for cp in sorted(entries):
                zo.writestr(str(cp), entries[cp])
        newzip = buf.getvalue()

        if keep_header:
            blob = tgt["data"][:tgt["zip_off"]] + newzip
        else:
            blob = PLAIN_FILE_HDR + build_header(name, author, desc, x_ref, entries) + newzip
        out_name = spec.get("out") or f"fill_{os.path.basename(tgt_path)}"
        out_path = os.path.join(outdir or os.path.dirname(tgt_path), out_name)
        if not dry:
            os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
            with open(out_path, "wb") as f:
                f.write(blob)

        row = {
            "target": os.path.basename(tgt_path), "out": out_path, "name": name,
            "x": x_ref, "entries_before": len(tgt["raw"]), "entries_after": len(entries),
            "added": len(added), "skipped": len(skipped),
            "s": s, "ox": ox, "oy": oy, "n_cjk": fit["n"],
            "ratio_med": round(fit["ratio_med"], 3),
            "ratio_5_95": [round(fit["ratio_lo"], 3), round(fit["ratio_hi"], 3)],
            "size": len(blob), "added_cps": added,
        }
        report.append(row)
        print(f"\n== {row['target']} → {os.path.basename(out_path)}")
        print(f"   名字={name} X={x_ref} 作者={author}")
        print(f"   条目 {row['entries_before']} → {row['entries_after']}（新增 {row['added']}，跳过空 {row['skipped']}）")
        print(f"   标定 s={s:.4f} ox={ox:.1f} oy={oy:.1f} (共有汉字 {fit['n']}，"
              f"变换后尺寸比中位 {fit['ratio_med']:.3f} [{fit['ratio_lo']:.2f},{fit['ratio_hi']:.2f}])")
        print(f"   输出 {out_path} {len(blob)}B")

    if "--report" in args:
        rp = args[args.index("--report") + 1]
        with open(rp, "w", encoding="utf-8") as f:
            f.write("# 数学符号补全构建报告\n\n")
            f.write(f"- 捐助（标准）：`{os.path.basename(donor_path)}`（{len(donor['raw'])} 条目，"
                    f"标准符号集 {len(std)} 项）\n\n")
            for row in report:
                f.write(f"## {row['target']}\n\n")
                f.write(f"- 输出：`{row['out']}`（{row['size']}B）\n")
                f.write(f"- 容器头：明文，名字 `{row['name']}`，X={row['x']}\n")
                f.write(f"- 条目 {row['entries_before']} → {row['entries_after']}，新增 {row['added']}\n")
                f.write(f"- 标定：s={row['s']:.4f} ox={row['ox']:.1f} oy={row['oy']:.1f}"
                        f"（共有汉字 {row['n_cjk']}，尺寸比中位 {row['ratio_med']}，5%~95% {row['ratio_5_95']}）\n\n")
                f.write("新增码点：\n\n```\n" + " ".join(f"U+{c:04X}" for c in row["added_cps"]) + "\n```\n\n")
            json.dump([{k: v for k, v in r.items() if k != "added_cps"} for r in report],
                      open(rp + ".json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
