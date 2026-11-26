#!/usr/bin/env python3
"""Fetch CC0 surfaces and models from Poly Haven (https://polyhaven.com, CC0 1.0) for the Unreal source art.

    python3 tools/ue/fetch_cc0.py tex <id> [2k|4k]      -> SourceArt/Environment/CC0/Textures/<id>/
    python3 tools/ue/fetch_cc0.py model <id> [1k|2k]    -> SourceArt/Environment/CC0/Models/<id>/  (FBX + textures)

Textures come in Unreal's conventions: base colour (sRGB), DirectX normal (nor_dx), ARM = AO/roughness/metal in
R/G/B (the same packing as Unreal's ORM), displacement. Each file's MD5 from Poly Haven's API is checked, and the
asset is recorded in CC0/manifest.json (id, kind, resolution, files, URL, licence). Nothing downloaded is executed.
"""
import hashlib
import json
import os
import sys
import urllib.request

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "unreal", "DeadFrequency", "SourceArt",
                    "Environment", "CC0")
API = "https://api.polyhaven.com"
UA = {"User-Agent": "dead-frequency-asset-fetch/1.0"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180) as r:
        return r.read()


def save(path, data, md5=None):
    if md5 and hashlib.md5(data).hexdigest() != md5:
        raise SystemExit("checksum mismatch for %s" % path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return os.path.basename(path)


def record(entry):
    p = os.path.join(ROOT, "manifest.json")
    data = json.load(open(p)) if os.path.exists(p) else {"source": "Poly Haven", "licence": "CC0 1.0", "assets": []}
    data["assets"] = [a for a in data["assets"] if a["id"] != entry["id"]] + [entry]
    data["assets"].sort(key=lambda a: (a["kind"], a["id"]))
    os.makedirs(ROOT, exist_ok=True)
    with open(p, "w") as f:
        json.dump(data, f, indent=1)


def tex(aid, res="2k"):
    files = json.loads(get(f"{API}/files/{aid}"))
    out = os.path.join(ROOT, "Textures", aid)
    got = []
    for key, fmt, suffix in (("Diffuse", "jpg", "diff"), ("nor_dx", "png", "nor_dx"), ("arm", "jpg", "arm"),
                             ("Displacement", "png", "disp")):
        if key not in files or res not in files[key]:
            continue
        f = files[key][res].get(fmt) or next(iter(files[key][res].values()))
        ext = f["url"].rsplit(".", 1)[-1]
        got.append(save(os.path.join(out, f"{aid}_{suffix}_{res}.{ext}"), get(f["url"]), f.get("md5")))
    record({"id": aid, "kind": "texture", "res": res, "files": got, "url": f"https://polyhaven.com/a/{aid}"})
    print("texture", aid, res, got)


def model(aid, res="1k"):
    files = json.loads(get(f"{API}/files/{aid}"))
    f = files["fbx"][res]["fbx"]
    out = os.path.join(ROOT, "Models", aid)
    got = [save(os.path.join(out, f"{aid}.fbx"), get(f["url"]), f.get("md5"))]
    for rel, v in f.get("include", {}).items():
        got.append(save(os.path.join(out, rel), get(v["url"]), v.get("md5")))
    record({"id": aid, "kind": "model", "res": res, "files": got, "url": f"https://polyhaven.com/a/{aid}"})
    print("model", aid, res, len(got), "files")


if __name__ == "__main__":
    kind, aid = sys.argv[1], sys.argv[2]
    res = sys.argv[3] if len(sys.argv) > 3 else ("2k" if kind == "tex" else "1k")
    {"tex": tex, "model": model}[kind](aid, res)
