#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
check_metadata.py — 检查图片/视频文件是否含「生成合成」隐式标识（对应 B3）

判据（GB 45438-2025 与《标识办法》第 4、5 条）：
  * PNG 文本块 / EXIF UserComment / XMP 中出现 AIGC、生成合成、c2pa、ContentCredentials
  * 文件含服务商名称或编码、内容编号字段
  * C2PA manifest（JUMBF / c2pa box）

用法：
  python tools/check_metadata.py <file> [more files...]
  python tools/check_metadata.py --dir data/verified
输出 JSON：{"file":..., "has_generated_flag":bool, "signals":[...], "verdict":"pass|fail"}
"""
import json
import os
import re
import struct
import sys

AIGC_PAT = re.compile(
    r"(AIGC|AI生成|生成合成|人工智能生成|c2pa|ContentCredentials|C2PA|"
    r"Software\s*=\s*[^;]{0,60}(AI|Midjourney|Stable|DALL|豆包|即梦|可灵|通义|文心))",
    re.I)


def read_png(path):
    signals = []
    with open(path, "rb") as f:
        data = f.read()
    if not data.startswith(b"\x89PNG"):
        return None
    i = 8
    while i + 8 <= len(data):
        ln = struct.unpack(">I", data[i:i + 4])[0]
        typ = data[i + 4:i + 8]
        chunk = data[i + 8:i + 8 + ln]
        if typ in (b"tEXt", b"iTXt", b"zTXt"):
            key = chunk.split(b"\x00", 1)[0].decode("latin-1", "ignore")
            val = chunk.split(b"\x00", 1)[-1].decode("utf-8", "ignore")
            signals.append(("png_" + key, val[:200]))
        if typ == b"iDOT" or typ == b"caBX":
            signals.append(("png_" + typ.decode("latin-1"), "c2pa jumbf"))
        i += 12 + ln
        if typ == b"IEND":
            break
    return signals


def read_jpeg(path):
    signals = []
    with open(path, "rb") as f:
        data = f.read()
    if not data.startswith(b"\xff\xd8"):
        return None
    # EXIF / XMP 粗略扫描
    for m in re.finditer(rb"(http://ns\.adobe\.com/xmp/1\.0/|c2pa|AIGC|UserComment)", data[:400000]):
        sig = m.group(1).decode("latin-1", "ignore")
        signals.append(("jpeg_" + sig[:30], data[m.start():m.start() + 160].decode("latin-1", "ignore")))
    return signals


def read_mp4(path):
    signals = []
    with open(path, "rb") as f:
        data = f.read(2_000_000)
    for tag in (b"c2pa", b"uuid", b"AIGC", b"XMP:"):
        if tag in data:
            signals.append(("mp4_" + tag.decode("latin-1"), "box present"))
    return signals


def check(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".png":
        sig = read_png(path)
    elif ext in (".jpg", ".jpeg"):
        sig = read_jpeg(path)
    elif ext in (".mp4", ".mov"):
        sig = read_mp4(path)
    else:
        sig = None
    if sig is None:
        return {"file": path, "supported": False, "verdict": "unsupported"}
    hits = []
    for key, val in sig:
        if AIGC_PAT.search(key + " " + val):
            hits.append(f"{key}: {AIGC_PAT.search(key + ' ' + val).group(0)[:80]}")
    return {"file": path, "supported": True,
            "has_generated_flag": bool(hits), "signals": hits[:8],
            "verdict": "pass" if hits else "fail",
            "note": "含生成合成隐式标识" if hits else "未检出生成合成隐式标识字段"}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--dir" in sys.argv:
        d = sys.argv[sys.argv.index("--dir") + 1]
        files = [os.path.join(d, f) for f in os.listdir(d) if os.path.splitext(f)[1].lower() in
                 (".png", ".jpg", ".jpeg", ".mp4", ".mov")]
    else:
        files = args
    if not files:
        print(__doc__)
        return
    out = [check(f) for f in files]
    print(json.dumps(out if len(out) > 1 else out[0], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
