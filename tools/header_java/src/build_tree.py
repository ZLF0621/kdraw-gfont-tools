import os, struct, shutil, sys

SRC = r"D:\Projects\kdraw-gfont-tools\re\classes5"
DST = r"D:\Projects\kdraw-gfont-tools\re\apptree"
if os.path.isdir(DST):
    shutil.rmtree(DST)
os.makedirs(DST, exist_ok=True)


def class_name(b):
    try:
        off = 8
        cp_count = struct.unpack_from('>H', b, off)[0]; off += 2
        utf = {}
        cls_idx = {}
        i = 1
        while i < cp_count:
            tag = b[off]; off += 1
            if tag == 1:
                l = struct.unpack_from('>H', b, off)[0]; off += 2
                utf[i] = b[off:off+l].decode('utf-8', 'replace'); off += l
            elif tag in (3, 4):
                off += 4
            elif tag in (5, 6):
                off += 8; i += 1
            elif tag == 7:
                cls_idx[i] = struct.unpack_from('>H', b, off)[0]; off += 2
            elif tag in (8, 16, 19, 20):
                off += 2
            elif tag in (9, 10, 11, 12, 17, 18):
                off += 4
            elif tag == 15:
                off += 3
            else:
                return None
            i += 1
        # access_flags, this_class
        off += 2
        this_class = struct.unpack_from('>H', b, off)[0]
        return utf.get(cls_idx.get(this_class))
    except Exception:
        return None


def parse_len(b):
    import struct as st
    if b[:4] != bytes([0xca,0xfe,0xba,0xbe]): return None
    try:
        off = 8
        cp = st.unpack_from('>H', b, off)[0]; off += 2
        i = 1
        while i < cp:
            t = b[off]; off += 1
            if t == 1:
                l = st.unpack_from('>H', b, off)[0]; off += 2 + l
            elif t in (3,4): off += 4
            elif t in (5,6): off += 8; i += 1
            elif t in (7,8,16,19,20): off += 2
            elif t in (9,10,11,12,17,18): off += 4
            elif t == 15: off += 3
            else: return None
            i += 1
        off += 6
        n_if = st.unpack_from('>H', b, off)[0]; off += 2 + 2*n_if
        def skip(off):
            n = st.unpack_from('>H', b, off)[0]; off += 2
            for _ in range(n):
                off += 6
                na = st.unpack_from('>H', b, off)[0]; off += 2
                for _ in range(na):
                    off += 2
                    al = st.unpack_from('>I', b, off)[0]; off += 4 + al
            return off
        off = skip(off); off = skip(off)
        na = st.unpack_from('>H', b, off)[0]; off += 2
        for _ in range(na):
            off += 2
            al = st.unpack_from('>I', b, off)[0]; off += 4 + al
        return off
    except Exception:
        return None

n = 0
skipped = 0
for fn in os.listdir(SRC):
    if not fn.endswith('.class'):
        continue
    data = open(os.path.join(SRC, fn), 'rb').read()
    name = class_name(data)
    if not name or '/' not in name and not name:
        skipped += 1
        continue
    # only keep app classes (skip JDK ones)
    if name.startswith(('java/', 'javax/', 'sun/', 'jdk/', 'com/sun/')):
        continue
    ln = parse_len(data)
    if ln is None:
        skipped += 1
        continue
    p = os.path.join(DST, name + '.class')
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'wb').write(data[:ln])
    n += 1
print("placed", n, "skipped", skipped)
