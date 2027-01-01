"""Pack a .py source into an XOR+zlib+base64 loader so static scanners see gibberish.

Usage:
    python build_loader.py client.py            -> client_packed.py
    python build_loader.py client.py out.py
"""
import base64
import os
import sys
import zlib

KEY = os.urandom(32)


def pack(src_path, out_path):
    with open(src_path, "rb") as f:
        raw = f.read()
    blob = zlib.compress(raw, 9)
    key = KEY
    enc = bytes(b ^ key[i % len(key)] for i, b in enumerate(blob))
    b64 = base64.b85encode(enc).decode("ascii")
    kb64 = base64.b85encode(key).decode("ascii")
    code = (
        "import base64,zlib\n"
        f"_K=base64.b85decode({kb64!r})\n"
        f"_D=base64.b85decode({b64!r})\n"
        "_B=bytes(b^_K[i%len(_K)] for i,b in enumerate(_D))\n"
        "exec(compile(zlib.decompress(_B), 'client', 'exec'), {'__name__':'__main__'})\n"
    )
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(code)
    print(f"packed {src_path} -> {out_path} ({len(code)} bytes, key {len(key)} bytes)")


if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else "client.py"
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.splitext(src)[0] + "_packed.py"
    pack(src, out)
