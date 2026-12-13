"""Checks the Python port against the shared language-neutral vectors in ../../test,
and cross-checks random inputs against the JavaScript reference implementation (needs node)."""

import json
import os
import random
import shutil
import subprocess

import pytest

import pbcode
from pbcode import CastCodeError

HERE = os.path.dirname(os.path.abspath(__file__))
VECTORS_DIR = os.path.normpath(os.path.join(HERE, "..", "..", "test"))
JS_INDEX = os.path.normpath(os.path.join(HERE, "..", "..", "index.js"))


def read_json(name):
    with open(os.path.join(VECTORS_DIR, name), encoding="utf-8") as f:
        return json.load(f)


VECTORS = read_json("vectors.json")["vectors"]
INVALID = read_json("invalid.json")["cases"]
SKIP = read_json("skip.json")["cases"]


@pytest.mark.parametrize("v", VECTORS, ids=[v["id"] for v in VECTORS])
def test_vector(v):
    assert pbcode.encode(v["input"]) == v["code"]
    back = pbcode.decode(v["code"])
    assert back["code"] == v["code"]
    assert back["identity"] == v["identity"]
    assert pbcode.encode(back["cast"]) == v["code"]
    assert pbcode.identity_of(v["code"]) == v["identity"]
    assert pbcode.format(v["code"]) == v["display"]
    assert pbcode.decode(v["display"].lower())["code"] == v["code"]
    assert bytes(pbcode._text_to_bytes(v["code"])).hex() == v["hex"]


@pytest.mark.parametrize("c", INVALID, ids=[c["id"] for c in INVALID])
def test_invalid(c):
    with pytest.raises(CastCodeError) as e:
        pbcode.decode(c["code"])
    assert e.value.code == c["error"]


@pytest.mark.parametrize("c", SKIP, ids=[c["id"] for c in SKIP])
def test_skip(c):
    assert pbcode.decode(c["code"])["code"] == c["reencoded"]


def test_collection():
    with open(os.path.join(VECTORS_DIR, "collection.pbc"), encoding="utf-8", newline="") as f:
        col = pbcode.read_collection(f.read())
    assert [r["line"] for r in col] == [3, 5, 6, 7, 8]
    assert col[0]["code"] == VECTORS[0]["code"]
    assert col[1]["code"] == VECTORS[2]["code"]
    assert col[2]["identity"] == col[0]["identity"]
    assert isinstance(col[3]["error"], CastCodeError) and col[3]["error"].code == "checksum"
    assert col[4]["code"] == VECTORS[3]["code"]


def test_full_width_comment_and_scene_round_trip():
    col = pbcode.read_collection("＃ note\n" + VECTORS[0]["code"])
    assert [r["line"] for r in col] == [2]
    for v in VECTORS:
        cast = pbcode.decode(v["code"])["cast"]
        assert pbcode.encode(pbcode.from_scene(pbcode.to_scene(cast)), identity=True) == v["identity"]


def test_error_details():
    with pytest.raises(CastCodeError) as e:
        pbcode.decode(VECTORS[0]["code"][:-1] + "9")
    assert e.value.code == "checksum" and isinstance(e.value.position, int)
    with pytest.raises(CastCodeError) as e:
        pbcode.encode({"method": "meihua", "time": {"y": 2026, "mo": 1, "d": 1}, "numbers": [1, 2, 3], "question": "字" * 31})
    assert e.value.code == "too-long" and e.value.limit == 30


# ---------- random cross-check against the JavaScript reference ----------

NODE_SCRIPT = r"""
const pbc = require(process.argv[1])
const input = JSON.parse(require('fs').readFileSync(0, 'utf8'))
const run = (fn) => {
  try { return { ok: fn() } } catch (e) {
    return e instanceof pbc.CastCodeError ? { err: e.code, position: e.position === undefined ? null : e.position, field: e.field === undefined ? null : e.field } : { throw: e.name }
  }
}
const out = {
  encode: input.encode.map((c) => run(() => [pbc.encode(c), pbc.encode(c, { identity: true }), pbc.toScene(c)])),
  decode: input.decode.map((t) => run(() => pbc.decode(t))),
  scene: input.scene.map((s) => run(() => pbc.fromScene(s))),
  collection: run(() => pbc.readCollection(input.collection).map((r) => r.error ? { line: r.line, text: r.text, error: r.error.code } : r)),
}
process.stdout.write(JSON.stringify(out))
"""


def py_run(fn):
    try:
        return {"ok": fn()}
    except CastCodeError as e:
        return {"err": e.code, "position": e.position, "field": e.field}
    except Exception as e:  # noqa: BLE001
        return {"throw": type(e).__name__}


CHARS = (
    list("abcXYZ019 ")
    + list("问事能否过钱财事业感情学业寻物出行财运健康")
    + ["é", "é", "Ａ", "　", "﻿", "\x1c", "\x85", " ", "​", "\U0001f600", "\ud800", "\t", "ẛ̣"]
)


def rand_text(rng, n):
    return "".join(rng.choice(CHARS) for _ in range(n))


def rand_time(rng):
    r = rng.random()
    if r < 0.6:
        t = {"y": rng.randint(1900, 2100), "mo": rng.randint(1, 12), "d": rng.randint(1, 28), "h": rng.randint(0, 23), "mi": rng.randint(0, 59), "s": rng.randint(0, 59)}
    elif r < 0.75:
        t = {"y": rng.randint(-271822, 275761), "mo": rng.randint(1, 12), "d": rng.randint(1, 31), "h": rng.randint(0, 23), "mi": rng.randint(0, 59), "s": rng.randint(0, 59)}
    elif r < 0.8:
        t = rng.choice([
            {"y": 275760, "mo": 9, "d": 13, "h": 0, "mi": 0, "s": 0},
            {"y": 275760, "mo": 9, "d": 13, "h": 0, "mi": 0, "s": 1},
            {"y": -271821, "mo": 4, "d": 20, "h": 0, "mi": 0, "s": 0},
            {"y": -271821, "mo": 4, "d": 19, "h": 23, "mi": 59, "s": 59},
            {"y": 0, "mo": 2, "d": 29}, {"y": 1900, "mo": 2, "d": 29}, {"y": 2000, "mo": 2, "d": 29}, {"y": -4, "mo": 2, "d": 29},
        ])
    elif r < 0.9:
        t = {"y": rng.randint(1900, 2100), "mo": rng.randint(0, 13), "d": rng.randint(0, 32), "h": rng.randint(-1, 24), "mi": rng.randint(0, 60), "s": rng.randint(0, 60)}
    else:
        t = {"y": rng.choice([2026, 2026.0, 2026.5, "2026", None]), "mo": rng.choice([1, 1.0]), "d": 1}
        for k in ("h", "mi", "s"):
            if rng.random() < 0.5:
                t[k] = rng.choice([0, 1.0, None, 59])
    return t


def rand_cast(rng):
    method = rng.choice(["meihua"] * 4 + ["xiaoliuren"] * 3 + ["liuren"] * 4 + ["bogus"])
    cast = {"method": method, "time": rand_time(rng)}
    r = rng.random()
    if r < 0.3:
        cast["offset"] = rng.choice([480, 0, -300, 1080, -1080, 1081, 480.0, 330, "60", None])
    elif r < 0.4:
        cast["offset"] = rng.randint(-1200, 1200)
    if method == "meihua" or (method != "liuren" and rng.random() < 0.5) or rng.random() < 0.05:
        r = rng.random()
        if r < 0.7:
            cast["numbers"] = [rng.randint(0, 10 ** rng.randint(1, 6)) for _ in range(3)]
        elif r < 0.8:
            cast["numbers"] = [rng.choice([2 ** 53 - 1, 2 ** 53, 0, 7.0, 7.5, -1]) for _ in range(3)]
        elif r < 0.9:
            cast["numbers"] = [rng.choice(["12", " 3 ", "", "0x1f", "1e2", "1_0", "abc", True, None]) for _ in range(3)]
        else:
            cast["numbers"] = [rng.randint(0, 99) for _ in range(rng.choice([2, 4]))]
    if method == "liuren" or rng.random() < 0.05:
        r = rng.random()
        if r < 0.5:
            cast["longitude"] = round(rng.uniform(-181, 181), rng.randint(0, 4))
        elif r < 0.7:
            cast["longitude"] = rng.randint(-36000, 36000) / 200 + rng.choice([0, 0.005, -0.005])
        elif r < 0.85:
            cast["longitude"] = rng.choice(["120.86", "", " ", "-73.99", "abc", 0, 180, -180, 180.004, 180.005, -180.005, 0.125, -0.125, 2.675, None])
    if method == "liuren" or rng.random() < 0.05:
        if rng.random() < 0.6:
            cast["overrides"] = {
                "monthGeneral": rng.choice([None, None, "子", "亥", "午", "甲", ""]),
                "hourBranch": rng.choice([None, None, "寅", "酉", 3]),
                "nobleMode": rng.choice([None, None, "day", "night", "dusk"]),
            }
    if rng.random() < 0.5:
        cast["question"] = rand_text(rng, rng.choice([rng.randint(0, 12), rng.randint(25, 34)]))
    if rng.random() < 0.5:
        pool = list(pbcode.TAG_BITS) + ["财运", "  感情 ", "", None] + [rand_text(rng, rng.randint(1, 9)) for _ in range(3)]
        cast["tags"] = [rng.choice(pool) for _ in range(rng.randint(0, 5))]
    if rng.random() < 0.4:
        cast["accuracy"] = rng.choice(["符合", "部分", "不符", "挺准", "半准", "不准", "准", "", None, 1])
    return cast


def rand_field_bytes(rng):
    """Random, mostly near-valid field streams: exercises the canonical-form checks."""
    fields = [(0, [rng.choice([1, 1, 1, 2, 3, 4, 0])])]
    if rng.random() < 0.9:
        secs = rng.randint(-(2 ** 40), 2 ** 40)
        z = secs * 2 if secs >= 0 else -secs * 2 - 1
    else:
        z = rng.randint(0, 2 ** 53 - 1)
    fields.append((1, pbcode._uvarint_bytes([z])))
    for num in sorted(rng.sample([2, 3, 4, 5, 6, 64, 65, 66, 66, 67, 70, 90, 127, 128], rng.randint(0, 5))):
        if num in (3, 5):
            vals = [rng.randint(0, 14) for _ in range(rng.choice([3, 3, 3, 2]))]
            fields.append((num, pbcode._uvarint_bytes(vals)))
        elif num in (64, 66):
            t = rand_text(rng, rng.randint(0, 10))
            try:
                fields.append((num, list(t.encode("utf-8"))))
            except UnicodeEncodeError:
                fields.append((num, [0xED, 0xA0, 0x80]))
        else:
            v = rng.choice([0, 1, 2, 3, 4, 127, 128, 960, 961, 2160, 36000, 36001, 2 ** 53 - 1])
            fields.append((num, pbcode._uvarint_bytes([v])))
    data = pbcode._fields_to_bytes(fields)
    r = rng.random()
    if r < 0.15 and data:
        i = rng.randrange(len(data))
        data[i] = rng.randrange(256)
    elif r < 0.2:
        data = data[: rng.randrange(len(data) + 1)]
    elif r < 0.25:
        data = data + [rng.randrange(256) for _ in range(rng.randint(1, 4))]
    elif r < 0.3:
        data = [rng.randrange(256) for _ in range(rng.randint(0, 20))]
    return data


def mutate_text(rng, code):
    r = rng.random()
    s = list(code)
    if r < 0.2:
        i = rng.randrange(len(s))
        s[i] = rng.choice(pbcode.ALPHABET + "OILU!")
    elif r < 0.3:
        del s[rng.randrange(len(s))]
    elif r < 0.4:
        s.insert(rng.randrange(len(s) + 1), rng.choice(pbcode.ALPHABET))
    elif r < 0.5:
        i = rng.randrange(len(s) - 1)
        s[i], s[i + 1] = s[i + 1], s[i]
    elif r < 0.6:
        return pbcode.format(code, rng.choice([3, 4, 5])).lower()
    elif r < 0.7:
        return " " + "—".join(pbcode.format(code).split("-")) + "​\n"
    elif r < 0.75:
        return "".join(chr(ord(c) + 0xFEE0) for c in code)  # full width
    elif r < 0.8:
        return code[: rng.randint(0, 9)]
    elif r < 0.85:
        return "PB" + "\U0001f600" * rng.randint(1, 5)
    elif r < 0.9:
        return code.replace("0", "O").replace("1", "l")
    return "".join(s)


def make_scene(rng, cast_scenes):
    r = rng.random()
    if cast_scenes and r < 0.5:
        return rng.choice(cast_scenes)
    if cast_scenes and r < 0.8:
        s = list(rng.choice(cast_scenes))
        op = rng.random()
        if op < 0.4:
            s[rng.randrange(len(s))] = rng.choice(pbcode._B64 + "=+/")
        elif op < 0.7:
            s.append(rng.choice(pbcode._B64))
        else:
            del s[-1]
        return "".join(s)
    data = rand_field_bytes(rng)
    out = []
    for i in range(0, len(data), 3):
        chunk = data[i : i + 3] + [0, 0]
        n = (chunk[0] << 16) | (chunk[1] << 8) | chunk[2]
        for k in range(min(4, -(-((len(data) - i) * 8) // 6))):
            out.append(pbcode._B64[(n >> (18 - 6 * k)) & 63])
    return "".join(out)


N_CASTS = 2000


@pytest.mark.skipif(shutil.which("node") is None, reason="node not available")
def test_random_cross_check_against_js():
    rng = random.Random(20261213)
    casts = [rand_cast(rng) for _ in range(N_CASTS)]
    py_enc = [py_run(lambda c=c: [pbcode.encode(c), pbcode.encode(c, identity=True), pbcode.to_scene(c)]) for c in casts]
    good_codes = [r["ok"][0] for r in py_enc if "ok" in r]
    scenes = [r["ok"][2] for r in py_enc if "ok" in r]

    texts = list(good_codes)
    texts += [mutate_text(rng, rng.choice(good_codes)) for _ in range(1500)]
    texts += [pbcode._bytes_to_text(rand_field_bytes(rng)) for _ in range(1500)]
    scene_inputs = [make_scene(rng, scenes) for _ in range(1000)]

    lines = ["﻿# head"]
    for t in rng.sample(texts, 60):
        lines.append(rng.choice(["", "  ", "＃ note", "# x", t, "  " + t + "\t"]))
    collection = rng.choice(["\r\n", "\n", "\r"]).join(lines)

    payload = json.dumps({"encode": casts, "decode": texts, "scene": scene_inputs, "collection": collection})
    proc = subprocess.run(["node", "-e", NODE_SCRIPT, JS_INDEX], input=payload.encode("utf-8"), capture_output=True, check=True)
    js = json.loads(proc.stdout.decode("utf-8"))

    mism = []
    for c, p, j in zip(casts, py_enc, js["encode"]):
        if p != j:
            mism.append(("encode", c, p, j))
    py_dec = [py_run(lambda t=t: pbcode.decode(t)) for t in texts]
    for t, p, j in zip(texts, py_dec, js["decode"]):
        if p != j:
            mism.append(("decode", t, p, j))
    for s, j in zip(scene_inputs, js["scene"]):
        p = py_run(lambda s=s: pbcode.from_scene(s))
        if p != j:
            mism.append(("scene", s, p, j))
    py_col = py_run(lambda: [{"line": r["line"], "text": r["text"], "error": r["error"].code} if "error" in r else r for r in pbcode.read_collection(collection)])
    if py_col != js["collection"]:
        mism.append(("collection", collection, py_col, js["collection"]))

    n_ok_dec = sum(1 for r in py_dec if "ok" in r)
    print(
        "cross-check: %d casts (%d encoded, %d rejected), %d decode inputs (%d decoded), %d scenes, 1 collection; mismatches: %d"
        % (len(casts), len(good_codes), len(casts) - len(good_codes), len(texts), n_ok_dec, len(scene_inputs), len(mism))
    )
    assert not mism, mism[:5]
