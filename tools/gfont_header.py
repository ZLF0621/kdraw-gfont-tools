"""gfont 加密头的解密工具（Java 后端 + Python 解析）。

用法:
    python gfont_header.py <字体.gfont> [更多文件...]
    python gfont_header.py --json <字体.gfont>

输出: 版本 / 加密段长度 L / 签名 / 字体类型 / 名字 / 作者 / X(缩放参考值) / 字符数。
"""
import base64
import json
import os
import struct
import subprocess
import sys
import zipfile

RE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "header_java")
APP = os.path.join(RE, "apptree")
CLS = os.path.join(RE, "decout")
KDRAW_JRE = r"C:\Program Files (x86)\kdraw(x64)\jre\bin\java.exe"


def find_java():
    for c in (KDRAW_JRE, r"C:\Program Files\Eclipse Adoptium\jdk-17.0.20.8-hotspot\bin\java.exe"):
        if os.path.exists(c):
            return c
    return "java"


def read_utf(d, off):
    n = struct.unpack_from(">H", d, off)[0]
    return d[off + 2:off + 2 + n].decode("utf-8", "replace"), off + 2 + n


def u16(d, off):
    return struct.unpack_from(">H", d, off)[0]


def u32(d, off):
    return struct.unpack_from(">I", d, off)[0]


def zip_entry_count(path):
    """真正的 ZIP 起点要逐个候选偏移试，加密头里会偶然出现 PK\\x03\\x04。"""
    raw = open(path, "rb").read()
    i = 0
    while True:
        i = raw.find(b"PK\x03\x04", i)
        if i < 0:
            return None
        try:
            with zipfile.ZipFile(path) as z:
                pass
        except Exception:
            pass
        try:
            import io
            with zipfile.ZipFile(io.BytesIO(raw[i:])) as z:
                n = len(z.namelist())
            if n > 10:
                return n
        except Exception:
            pass
        i += 1


def decrypt(path):
    """调 Java 侧解密，返回 (version, L, plaintext|None, error)。"""
    raw = open(path, "rb").read()
    version = struct.unpack_from(">I", raw, 0)[0]
    L = struct.unpack_from(">I", raw, 4)[0]
    out = subprocess.run(
        [find_java(), "-Dfile.encoding=UTF-8", "-cp", APP + os.pathsep + CLS, "Hdr", path],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if out.returncode != 0:
        return version, L, None, (out.stderr or "").strip()[:300]
    plain, err = None, None
    for line in out.stdout.splitlines():
        if line.startswith("B64\t"):
            plain = base64.b64decode(line[4:])
        elif line.startswith("ERR\t"):
            err = line[4:]
    return version, L, plain, err


def parse(path):
    version, L, plain, err = decrypt(path)
    info = {"file": os.path.basename(path), "version": version, "L": L}
    if plain is None:
        info["error"] = err or "decrypt failed"
        return info
    info["plain_len"] = len(plain)
    off = 0
    sig, off = read_utf(plain, off)
    info["sig"] = sig
    info["type"] = u32(plain, off); off += 4
    name, off = read_utf(plain, off)
    author, off = read_utf(plain, off)
    info["name"] = name
    info["author"] = author

    # 尾部按版本不同，用「ZIP 条目数」当锚点定位字符数字段，X 在它前面 4 字节。
    n_entries = zip_entry_count(path)
    info["zip_entries"] = n_entries
    tail = plain[off:]
    if n_entries:
        for p in range(0, len(tail) - 2):
            if u16(tail, p) == n_entries and p >= 4:
                info["count"] = n_entries
                info["X"] = u16(tail, p - 4)
                break
    info["tail_hex"] = tail[:40].hex(" ")
    return info


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    as_json = "--json" in sys.argv
    if not args:
        print(__doc__)
        return 1
    rows = [parse(p) for p in args]
    if as_json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return 0
    for r in rows:
        print(f"== {r['file']}")
        if "error" in r:
            print(f"   错误: {r['error']}")
            continue
        print(f"   版本={r['version']} L={r['L']} 明文={r['plain_len']}B 签名={r['sig']} 类型={r['type']}")
        print(f"   名字={r['name']}")
        print(f"   作者={r['author']}")
        print(f"   X={r.get('X')}  字符数={r.get('count')}  ZIP条目={r.get('zip_entries')}")
        print(f"   tail: {r['tail_hex']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
