#!/usr/bin/env python3
"""backfill_build.py — 用捐助字库补全目标字库缺失的符号，生成新字库（不改动原件）。

坐标：用两库共有汉字拟合各向同性缩放 s + 平移，把捐助字形搬进目标坐标系。
  实测 s(陈继世6/如果梦万国库) = 0.8644，两条独立路径（互为基准的两两拟合）互相印证。

两种输出：
  A 保留目标原加密头（默认）——名字/缩放/预览与原件字节一致，只在 ZIP 追加条目
  B 重建明文头（--plaintext X 名字）——名字可自定义，但 X 需正确，属实验性

用法:
  python tools/backfill_build.py <目标.gfont> <捐助.gfont> <输出.gfont> [--report r.md]
                                [--include-all] [--plaintext X 名字]
"""
import io
import os
import statistics
import struct
import sys
import zipfile

FONT_DIR = os.environ.get("KFONT_DIR", r"C:\Program Files (x86)\kdraw(x64)\gcodeFonts")

# 判定为「汉字」的区段（这些不补，避免中文风格混入）
CJK_RANGES = [(0x3400, 0x4DBF), (0x4E00, 0x9FFF), (0xF900, 0xFAFF),
              (0x20000, 0x2FA1F), (0x3000, 0x303F), (0xFF00, 0xFFEF)]

# 允许补入的区段（符号/标点/拉丁/希腊/数学……），排除泰文藏文假名 emoji 私用区
KEEP_RANGES = [(0x0020, 0x007F), (0x00A0, 0x00FF), (0x0100, 0x024F), (0x0370, 0x03FF),
               (0x2000, 0x206F), (0x2070, 0x209F), (0x20A0, 0x20CF), (0x2100, 0x214F),
               (0x2150, 0x218F), (0x2190, 0x21FF), (0x2200, 0x22FF), (0x2300, 0x23FF),
               (0x2460, 0x24FF), (0x25A0, 0x25FF), (0x2600, 0x26FF), (0x2900, 0x297F),
               (0x2980, 0x29FF), (0x2A00, 0x2AFF), (0x2B00, 0x2BFF), (0x3000, 0x303F),
               (0xFE30, 0xFE4F), (0xFE50, 0xFE6F), (0xFF00, 0xFFEF)]

# 供明文头使用的 30 个预览字（与官方字库一致的难字集）
PREVIEW_CP = [0x7E9B, 0x9B23, 0x897B, 0x7228, 0x6206, 0x9F37, 0x9E9F, 0x8DB1, 0x8629, 0x6525,
              0x7F35, 0x8E90, 0x7934, 0x6512, 0x908B, 0x9955, 0x652E, 0x52F0, 0x91B5, 0x736C,
              0x883C, 0x9995, 0x61FF, 0x8638, 0x705E, 0x9573, 0x87F9, 0x946B, 0x9E9D, 0x85E4]

PLAIN_FILE_HDR = bytes.fromhex("0000000300076b76")  # 取自明文官方字库（方正兰亭）


def in_ranges(cp, ranges):
    return any(a <= cp <= b for a, b in ranges)


def is_cjk(cp):
    return in_ranges(cp, CJK_RANGES)


def find_zip_offset(data):
    """定位 ZIP 起点；必须能真正读出条目，避免命中流里偶然的 PK\\x03\\x04。"""
    offs, i = [], data.find(b"PK\x03\x04")
    while i != -1:
        offs.append(i)
        i = data.find(b"PK\x03\x04", i + 1)
    for off in offs:
        try:
            with zipfile.ZipFile(io.BytesIO(data[off:])) as z:
                names = z.namelist()
                if len(names) <= 50:
                    continue
                for n in (names[0], names[len(names) // 2], names[-1]):
                    if not z.read(n):
                        raise ValueError("空条目")
                return off
        except Exception:  # noqa: BLE001
            continue
    return -1


def parse_payload(raw):
    """[u16 码点][u16 0][u16 浮点数][float32 x,y...][u32 点数][flags] → (点列表, 标志)"""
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


def metrics(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    return w, h, (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2


def fit_transform(tgt, don, min_pts=4):
    """共有汉字拟合各向同性缩放 s 与平移（中位数，抗离群）。"""
    pairs = []
    for cp, tv in tgt.items():
        dv = don.get(cp)
        if dv is None or not is_cjk(cp) or len(tv[0]) < min_pts or len(dv[0]) < min_pts:
            continue
        pairs.append((metrics(tv[0]), metrics(dv[0])))
    s = statistics.median((tm[0] * tm[1] / (dm[0] * dm[1])) ** 0.5
                          for tm, dm in pairs if dm[0] > 1 and dm[1] > 1)
    ox = statistics.median(tm[2] - s * dm[2] for tm, dm in pairs)
    oy = statistics.median(tm[3] - s * dm[3] for tm, dm in pairs)
    # 交叉验证：变换后尺寸比的中位偏差（两个不同字体，字形本身有差异，看分布是否居中）
    ratios = sorted((((dm[0] * s) / tm[0]) if tm[0] > 1 else 1) for tm, dm in pairs)
    stats = {"样本数": len(pairs), "s": s, "ox": ox, "oy": oy,
             "尺寸比中位": statistics.median(ratios),
             "尺寸比5%": ratios[int(len(ratios) * 0.05)], "尺寸比95%": ratios[int(len(ratios) * 0.95)]}
    return s, ox, oy, stats


def build_plaintext_header(name, x_ref, entries):
    """构造明文容器头：4 字符串 + X + 字符数 + 30 预览记录。"""
    hdr = b"enjoy" + struct.pack(">I", 4)
    for s in (name.encode("utf-8"), b"minis", "陈继世6 补数学符号".encode("utf-8"), b""):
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


def safe_repr(cp):
    if 0xD800 <= cp <= 0xDFFF or cp < 0x20:
        return f"[U+{cp:04X}]"
    return chr(cp)


def main():
    args = [a for a in sys.argv[1:]]
    if len(args) < 3:
        print(__doc__)
        return 1
    out_path = args[2]
    include_all = "--include-all" in args
    scale_override = None
    if "--scale" in args:
        scale_override = float(args[args.index("--scale") + 1])
    plain_x = plain_name = None
    if "--plaintext" in args:
        i = args.index("--plaintext")
        plain_x, plain_name = int(args[i + 1]), args[i + 2]
    report_path = args[args.index("--report") + 1] if "--report" in args else None
    tgt_name, don_name = args[0], args[1]

    tp = tgt_name if os.path.isabs(tgt_name) else os.path.join(FONT_DIR, tgt_name)
    dp = don_name if os.path.isabs(don_name) else os.path.join(FONT_DIR, don_name)
    tdata, ddata = open(tp, "rb").read(), open(dp, "rb").read()
    toff, doff = find_zip_offset(tdata), find_zip_offset(ddata)
    tz = zipfile.ZipFile(io.BytesIO(tdata[toff:]))
    dz = zipfile.ZipFile(io.BytesIO(ddata[doff:]))
    t_raw = {int(n): tz.read(n) for n in tz.namelist() if n.isdigit()}
    d_raw = {int(n): dz.read(n) for n in dz.namelist() if n.isdigit()}
    t_views = {cp: parse_payload(r) for cp, r in t_raw.items()}
    d_views = {cp: parse_payload(r) for cp, r in d_raw.items()}
    t_views = {cp: v for cp, v in t_views.items() if v}
    d_views = {cp: v for cp, v in d_views.items() if v}
    print(f"目标 {os.path.basename(tp)}: ZIP@{toff}, {len(t_raw)} 条目")
    print(f"捐助 {os.path.basename(dp)}: ZIP@{doff}, {len(d_raw)} 条目")

    s, ox, oy, stats = fit_transform(t_views, d_views)
    if scale_override is not None:
        # 只覆盖尺度，平移按新尺度重算，保持共用汉字中心对齐
        pairs = [(metrics(t_views[cp][0]), metrics(d_views[cp][0]))
                 for cp in t_views if cp in d_views and is_cjk(cp)
                 and len(t_views[cp][0]) >= 4 and len(d_views[cp][0]) >= 4]
        ox = statistics.median(tm[2] - scale_override * dm[2] for tm, dm in pairs)
        oy = statistics.median(tm[3] - scale_override * dm[3] for tm, dm in pairs)
        print(f"尺度被 --scale 覆盖: {s:.4f} → {scale_override:.4f}")
        s = scale_override
    print("拟合: s=%.4f ox=%.1f oy=%.1f (共有汉字 %d)" % (s, ox, oy, stats["样本数"]))
    print("交叉验证 尺寸比: 中位 %.3f, 5%%=%.3f, 95%%=%.3f (1.0 = 变换后与目标一致)"
          % (stats["尺寸比中位"], stats["尺寸比5%"], stats["尺寸比95%"]))

    if include_all:
        todo = [cp for cp in d_raw if cp not in t_raw and not is_cjk(cp)]
    else:
        todo = [cp for cp in d_raw if cp not in t_raw and in_ranges(cp, KEEP_RANGES)
                and not is_cjk(cp)]
    entries = dict(t_raw)
    added, skipped = [], []
    for cp in sorted(todo):
        v = d_views.get(cp)
        if not v or not v[0]:
            skipped.append(cp)
            continue
        pts, flags = v
        fl = []
        for x, y in pts:
            fl += [x * s + ox, y * s + oy]
        entries[cp] = (struct.pack(">HHH", cp, 0, len(fl))
                       + struct.pack(f">{len(fl)}f", *fl)
                       + struct.pack(">I", len(flags)) + bytes(flags))
        added.append(cp)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zo:
        for cp in sorted(entries):
            zo.writestr(str(cp), entries[cp])
    newzip = buf.getvalue()

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    if plain_x is not None:
        hdr = build_plaintext_header(plain_name, plain_x, entries)
        blob = PLAIN_FILE_HDR + hdr + newzip
        variant = f"B 明文头, X={plain_x}, 名字={plain_name}, 头 {len(hdr)}B"
    else:
        blob = tdata[:toff] + newzip
        variant = f"A 原加密头 {toff}B 字节不变"
    with open(out_path, "wb") as f:
        f.write(blob)

    print(f"\n变体 {variant}")
    print(f"新增 {len(added)} 项 (捐助侧空笔画跳过 {len(skipped)})")
    print(f"条目 {len(t_raw)} → {len(entries)};  输出 {out_path}  {os.path.getsize(out_path)}B")

    if report_path:
        with open(report_path, "w", encoding="utf-8") as f:
            f.write("# 补全构建报告\n\n")
            f.write(f"- 目标：`{os.path.basename(tp)}`（{len(t_raw)} 条目，ZIP@{toff}）\n")
            f.write(f"- 捐助：`{os.path.basename(dp)}`（{len(d_raw)} 条目）\n")
            f.write(f"- 输出：`{out_path}`（{len(entries)} 条目，{os.path.getsize(out_path)}B）\n")
            f.write(f"- 变体：{variant}\n")
            f.write(f"- 白名单区段：{'全部非汉字' if include_all else 'KEEP_RANGES 24 段'}\n\n")
            f.write("## 坐标变换\n\n```\nx' = %.4f * x + %.1f\ny' = %.4f * y + %.1f\n```\n\n" % (s, ox, s, oy))
            f.write(f"共有汉字 {stats['样本数']} 个。变换后尺寸比中位 {stats['尺寸比中位']:.3f}"
                    f"（5%~95%: {stats['尺寸比5%']:.3f}~{stats['尺寸比95%']:.3f}）\n\n")
            f.write(f"## 新增 {len(added)} 项\n\n")
            f.write("".join(safe_repr(cp) for cp in added) + "\n\n")
            if added:
                f.write("码点列表：\n\n```\n" + " ".join(f"U+{cp:04X}" for cp in added) + "\n```\n")


if __name__ == "__main__":
    main()
