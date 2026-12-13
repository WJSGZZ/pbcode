# pbcode (Python)

PBC (PBCode, 卦码) is a permanent, checksummed, one-line code for a divination cast — Meihua Yishu, Xiao Liuren and Da Liuren. This package is a Python port of the JavaScript reference implementation in this repository and is tested against the same language-neutral vectors (`../test/`), plus a randomized cross-check against the JavaScript code. The format itself is defined in [SPEC.md](../SPEC.md).

No dependencies; Python 3.8+.

```sh
pip install pbcode
```

```python
import pbcode

code = pbcode.encode({
    "method": "meihua",
    "time": {"y": 2026, "mo": 12, "d": 10, "h": 14, "mi": 3, "s": 27},
    "numbers": [3, 8, 5],
})
pbcode.format(code)   # 'PB100-0G208-5VV2D-BC8D0-C1G62-0510Q-D68'

r = pbcode.decode("pb100-0g208-5vv2d-bc8d0-c1g62-0510q-d68")
r["cast"]       # {'method': 'meihua', 'time': {...}, 'numbers': [3, 8, 5]}
r["code"]       # canonical code
r["identity"]   # identity code: the cast without question, tags or feedback

try:
    pbcode.decode("PB1000G2085VV2DBC8D0C1G620510QD69")
except pbcode.CastCodeError as e:
    print(e.code, e.position, e)   # checksum 32 PBC 校验不通过，……
```

Casts are plain dicts with the same keys as the JavaScript API (`method`, `time`, `offset`, `numbers`, `longitude`, `overrides`, `question`, `tags`, `accuracy`), so JSON maps 1:1.

| Python | JavaScript |
| --- | --- |
| `encode(cast, identity=False)` | `encode(cast, { identity })` |
| `decode(text)` | `decode(text)` |
| `identity_of(text)` | `identityOf(text)` |
| `read_collection(text)` | `readCollection(text)` (SPEC §13) |
| `format(code, group=5)` | `format(code, group)` |
| `normalize_input(text)` | `normalizeInput(text)` (SPEC §8) |
| `to_scene(cast)` / `from_scene(scene)` | `toScene` / `fromScene` (SPEC §7.3) |
| `CastCodeError` (`.code`, `.position`, `.field`, `.limit`) | `CastCodeError` |

Error messages are the same Chinese messages as the reference implementation; match on `.code`, not on the text.

## Tests

```sh
uv run --with pytest --with-editable . pytest
```

The randomized cross-check runs only when `node` is available.

MIT License.
