"""PBC (PBCode, 卦码): a permanent, checksummed, one-line code for a divination cast.

Python port of the JavaScript reference implementation (``index.js`` in
https://github.com/WJSGZZ/pbcode). The format is defined in ``SPEC.md``; the
JavaScript implementation is the source of truth and this module is tested
against the same language-neutral vectors and against it directly.

Casts are plain dicts with the same keys as in JavaScript::

    {"method": "meihua", "time": {"y": 2026, "mo": 12, "d": 10, "h": 14, "mi": 3, "s": 27},
     "numbers": [3, 8, 5]}
"""

import math
import re
import unicodedata

__all__ = [
    "CastCodeError",
    "encode",
    "decode",
    "identity_of",
    "read_collection",
    "format",
    "normalize_input",
    "to_scene",
    "from_scene",
    "MAX_QUESTION",
    "TAG_BITS",
]

__version__ = "1.0.1"

VERSION = 1
HRP = "pb"
PREFIX = "PB"
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # Crockford Base32
BECH32M_CONST = 0x2BC830A3
CHECK_LEN = 6
MAX_UVARINT_BYTES = 9
MAX_SAFE_INTEGER = 2**53 - 1

# Method registry (SPEC §4.3)
METHODS = {
    1: {"name": "meihua", "required": (1, 3), "allowed": (1, 2, 3)},
    2: {"name": "xiaoliuren", "required": (1,), "allowed": (1, 2, 3)},
    3: {"name": "liuren", "required": (1,), "allowed": (1, 2, 4, 5)},
}
METHOD_ID = {"meihua": 1, "xiaoliuren": 2, "liuren": 3}

# Field numbers (SPEC §4.1, §4.2)
F_METHOD = 0
F_TIME = 1
F_OFFSET = 2
F_NUMBERS = 3
F_LONGITUDE = 4
F_LIUREN_OVERRIDES = 5
F_QUESTION = 64
F_TAGS = 65
F_CUSTOM_TAG = 66
F_ACCURACY = 67
KNOWN_IDENTITY = (0, 1, 2, 3, 4, 5)
DEFAULT_OFFSET = 480
MAX_OFFSET = 18 * 60
MAX_LONGITUDE = 18000
MAX_QUESTION = 30
MAX_CUSTOM_TAG = 8
MAX_TAGS = 3
# Permanent bit order of the built-in tags. Bit 2 was "财运", renamed "钱财"; the old name still maps to it.
TAG_BITS = ("感情", "事业", "钱财", "健康", "学业", "出行", "寻物")
TAG_ALIASES = {"财运": "钱财"}
ACCURACY = ("符合", "部分", "不符")
ACCURACY_ALIASES = {"挺准": "符合", "半准": "部分", "不准": "不符"}
ZHI = ("子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥")

# JavaScript Date range: ±8.64e15 ms
_MAX_DATE_SECONDS = 8_640_000_000_000


class CastCodeError(ValueError):
    """Raised for every invalid cast or code. ``.code`` is the same short code as in JavaScript."""

    def __init__(self, code, message, **extra):
        super().__init__(message)
        self.code = code
        self.message = message
        self.position = extra.pop("position", None)
        self.field = extra.pop("field", None)
        self.limit = extra.pop("limit", None)
        for k, v in extra.items():
            setattr(self, k, v)


def _fail(code, message, **extra):
    raise CastCodeError(code, message, **extra)


# ---------- JavaScript value semantics ----------
# JS WhiteSpace + LineTerminator: what String.prototype.trim and \s use (differs from str.strip()).
_JS_WS = "\t\n\x0b\x0c\r \xa0 " + "".join(chr(c) for c in range(0x2000, 0x200B)) + "    　﻿"
_INPUT_STRIP = set(_JS_WS) | set("-−﹘﹣－​‌‍⁠﻿") | {chr(c) for c in range(0x2010, 0x2016)}
_JS_DECIMAL = re.compile(r"[+-]?(?:Infinity|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)\Z")
_JS_RADIX = re.compile(r"0(?:([xX])[0-9a-fA-F]+|([oO])[0-7]+|([bB])[01]+)\Z")


def _js_trim(s):
    return s.strip(_JS_WS)


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _js_is_integer(v):
    """Number.isInteger: no coercion."""
    if not _is_num(v):
        return False
    return isinstance(v, int) or (math.isfinite(v) and v.is_integer())


def _is_uint(n):
    """Number.isSafeInteger(n) && n >= 0"""
    return _js_is_integer(n) and 0 <= n <= MAX_SAFE_INTEGER


def _js_number(v):
    """Number(v) for the value types JSON can carry."""
    if v is None:
        return 0
    if isinstance(v, bool):
        return 1 if v else 0
    if _is_num(v):
        return v
    if isinstance(v, str):
        s = _js_trim(v)
        if not s:
            return 0
        if _JS_DECIMAL.match(s):
            return float(s.replace("Infinity", "inf"))
        m = _JS_RADIX.match(s)
        if m:
            return int(s[2:], 16 if m.group(1) else 8 if m.group(2) else 2)
        return math.nan
    if isinstance(v, (list, tuple)):
        if not v:
            return 0
        if len(v) == 1:
            return _js_number(_js_string(v[0]) if v[0] is not None else "")
        return math.nan
    return math.nan


def _js_num_str(f):
    """Number.prototype.toString() for a float."""
    if f != f:
        return "NaN"
    if math.isinf(f):
        return "Infinity" if f > 0 else "-Infinity"
    if f == 0:
        return "0"
    sign = "-" if f < 0 else ""
    mant, _, exp = repr(abs(f)).partition("e")
    ip, _, fp = mant.partition(".")
    digits = ip + fp
    n = len(ip) + int(exp or 0)
    z = len(digits) - len(digits.lstrip("0"))
    digits = digits[z:].rstrip("0")
    n -= z
    k = len(digits)
    if k <= n <= 21:
        out = digits + "0" * (n - k)
    elif 0 < n <= 21:
        out = digits[:n] + "." + digits[n:]
    elif -6 < n <= 0:
        out = "0." + "0" * (-n) + digits
    else:
        e = n - 1
        es = ("+" if e >= 0 else "-") + str(abs(e))
        out = (digits if k == 1 else digits[0] + "." + digits[1:]) + "e" + es
    return sign + out


def _js_string(v):
    """String(v) for the value types JSON can carry."""
    if isinstance(v, str):
        return v
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return _js_num_str(v)
    if isinstance(v, (list, tuple)):
        return ",".join("" if x is None else _js_string(x) for x in v)
    if isinstance(v, dict):
        return "[object Object]"
    return str(v)


def _js_truthy(v):
    if v is None or v is False:
        return False
    if _is_num(v):
        return v != 0 and v == v
    if isinstance(v, str):
        return v != ""
    return True


def _utf16_len(s):
    return sum(2 if ord(c) > 0xFFFF else 1 for c in s)


# ---------- integers ----------
def _zigzag(n):
    if not (_js_is_integer(n) and abs(n) <= MAX_SAFE_INTEGER):
        _fail("range", "整数超出范围")
    n = int(n)
    return n * 2 if n >= 0 else -n * 2 - 1


def _unzigzag(v):
    return v // 2 if v % 2 == 0 else -(v + 1) // 2


def _write_uvarint(out, n):
    if not _is_uint(n):
        _fail("range", "整数超出范围")
    n = int(n)
    while n >= 0x80:
        out.append((n % 0x80) + 0x80)
        n //= 0x80
    out.append(n)


def _read_uvarint(data, pos):
    value = 0
    scale = 1
    for i in range(MAX_UVARINT_BYTES):
        if pos + i >= len(data):
            _fail("truncated", "数据不完整")
        b = data[pos + i]
        value += (b & 0x7F) * scale
        if value > MAX_SAFE_INTEGER:
            _fail("range", "整数超出范围")
        if b < 0x80:
            if i > 0 and b == 0:
                _fail("noncanonical", "整数不是最短写法")
            return value, pos + i + 1
        scale *= 0x80
    _fail("range", "整数过长")


def _read_uvarints(data):
    out = []
    pos = 0
    while pos < len(data):
        v, pos = _read_uvarint(data, pos)
        out.append(v)
    return out


def _uvarint_bytes(values):
    out = []
    for n in values:
        _write_uvarint(out, n)
    return out


# ---------- text ----------
def _nfc(s):
    return unicodedata.normalize("NFC", s)


def _utf8_encode(s):
    for ch in s:
        if 0xD800 <= ord(ch) <= 0xDFFF:
            _fail("text", "文字里有无效字符")
    return list(s.encode("utf-8"))


def _utf8_decode(data):
    try:
        return bytes(data).decode("utf-8", "strict")
    except UnicodeDecodeError:
        _fail("text", "文字不是合法 UTF-8")


def _clean_text(s, limit, what):
    t = _nfc(_js_trim("" if s is None else _js_string(s)))
    if len(t) > limit:
        _fail("too-long", "%s超过 %d 字" % (what, limit), limit=limit)
    return t


def _check_stored_text(data, limit, what):
    s = _utf8_decode(data)
    if not s:
        _fail("noncanonical", "%s为空" % what)
    if _nfc(s) != s:
        _fail("noncanonical", "%s不是规范的 Unicode 写法" % what)
    if s != _js_trim(s):
        _fail("noncanonical", "%s首尾有空白" % what)
    if len(s) > limit:
        _fail("too-long", "%s超过 %d 字" % (what, limit), limit=limit)
    return s


# ---------- time: local wall-clock time <-> seconds since 1970-01-01 00:00:00 ----------
# Proleptic Gregorian calendar with a year 0 and negative years, like JavaScript's Date.
def _days_from_civil(y, m, d):
    y -= 1 if m <= 2 else 0
    era = y // 400
    yoe = y - era * 400
    doy = (153 * ((m + 9) % 12) + 2) // 5 + d - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


def _civil_from_days(z):
    z += 719468
    era = z // 146097
    doe = z - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    d = doy - (153 * mp + 2) // 5 + 1
    m = mp + 3 if mp < 10 else mp - 9
    return yoe + era * 400 + (1 if m <= 2 else 0), m, d


def _days_in_month(y, m):
    if m == 2:
        return 29 if y % 4 == 0 and (y % 100 != 0 or y % 400 == 0) else 28
    return 30 if m in (4, 6, 9, 11) else 31


def _wall_seconds(t):
    if not isinstance(t, dict):
        t = {}
    parts = [t.get("y"), t.get("mo"), t.get("d"), t.get("h", 0), t.get("mi", 0), t.get("s", 0)]
    if not all(_js_is_integer(v) for v in parts):
        _fail("time", "开始时间无效")
    y, mo, d, h, mi, s = (int(v) for v in parts)
    if (
        not 1 <= mo <= 12
        or not 1 <= d <= _days_in_month(y, mo)
        or not 0 <= h <= 23
        or not 0 <= mi <= 59
        or not 0 <= s <= 59
        or abs(y) > 300000
    ):
        _fail("time", "开始时间无效")
    sec = _days_from_civil(y, mo, d) * 86400 + h * 3600 + mi * 60 + s
    if abs(sec) > _MAX_DATE_SECONDS:
        _fail("time", "开始时间无效")
    return sec


def _wall_parts(sec):
    if abs(sec) > _MAX_DATE_SECONDS:
        _fail("time", "开始时间无效")
    days, rem = divmod(sec, 86400)
    y, mo, d = _civil_from_days(days)
    return {"y": y, "mo": mo, "d": d, "h": rem // 3600, "mi": rem // 60 % 60, "s": rem % 60}


# ---------- binary layer ----------
def _cast_to_fields(cast, identity_only):
    """cast -> [(num, bytes)] already in canonical order."""
    if not _js_truthy(cast) or not isinstance(cast, (dict, list, tuple)):
        _fail("input", "缺少卦的信息")
    if not isinstance(cast, dict):
        cast = {}
    method = cast.get("method")
    method_id = METHOD_ID.get(method) if isinstance(method, str) else None
    if not method_id:
        _fail("method", "不认识的方法")
    spec = METHODS[method_id]
    fields = []

    def put(num, data):
        fields.append((num, list(data)))

    put(F_METHOD, _uvarint_bytes([method_id]))
    put(F_TIME, _uvarint_bytes([_zigzag(_wall_seconds(cast.get("time")))]))

    offset = cast.get("offset")
    if offset is None:
        offset = DEFAULT_OFFSET
    if not _js_is_integer(offset) or abs(offset) > MAX_OFFSET:
        _fail("range", "时区偏移无效")
    if offset != DEFAULT_OFFSET:
        put(F_OFFSET, _uvarint_bytes([_zigzag(offset)]))

    numbers = cast.get("numbers")
    if numbers is not None:
        if F_NUMBERS not in spec["allowed"]:
            _fail("field", "这种方法不用报数")
        if not isinstance(numbers, (list, tuple)):
            raise TypeError("numbers must be a list")
        nums = [_js_number(n) for n in numbers]
        if len(nums) != 3 or not all(_is_uint(n) for n in nums):
            _fail("numbers", "报数必须是三个非负整数")
        put(F_NUMBERS, _uvarint_bytes(nums))
    elif F_NUMBERS in spec["required"]:
        _fail("numbers", "缺少报数")

    longitude = cast.get("longitude")
    if longitude is not None and longitude != "":
        if F_LONGITUDE not in spec["allowed"]:
            _fail("field", "这种方法不用经度")
        x = _js_number(longitude) * 100
        if not math.isfinite(x):
            _fail("range", "经度无效")
        lon = math.floor(x)
        if x - lon >= 0.5:  # Math.round: ties toward +infinity
            lon += 1
        if abs(lon) > MAX_LONGITUDE:
            _fail("range", "经度无效")
        put(F_LONGITUDE, _uvarint_bytes([_zigzag(lon)]))

    ov = cast.get("overrides")
    if not isinstance(ov, dict):
        ov = {}
    mg_v, hb_v, nm_v = ov.get("monthGeneral"), ov.get("hourBranch"), ov.get("nobleMode")
    mg = ZHI.index(mg_v) + 1 if _js_truthy(mg_v) and isinstance(mg_v, str) and mg_v in ZHI else 0
    hb = ZHI.index(hb_v) + 1 if _js_truthy(hb_v) and isinstance(hb_v, str) and hb_v in ZHI else 0
    nm = 1 if nm_v == "day" else 2 if nm_v == "night" else 0
    if (_js_truthy(mg_v) and mg == 0) or (_js_truthy(hb_v) and hb == 0) or (_js_truthy(nm_v) and nm == 0):
        _fail("overrides", "手动改动无效")
    if mg or hb or nm:
        if F_LIUREN_OVERRIDES not in spec["allowed"]:
            _fail("field", "这种方法没有手动改动")
        put(F_LIUREN_OVERRIDES, _uvarint_bytes([mg, hb, nm]))

    if not identity_only:
        q = _clean_text(cast.get("question"), MAX_QUESTION, "备注")
        if q:
            put(F_QUESTION, _utf8_encode(q))

        raw_tags = cast.get("tags")
        if not _js_truthy(raw_tags):
            raw_tags = []
        if not isinstance(raw_tags, (list, tuple)):
            raise TypeError("tags must be a list")
        tags = []
        for t in raw_tags:
            c = _clean_text(t, MAX_CUSTOM_TAG, "标签")
            s = TAG_ALIASES.get(c, c)
            if s and s not in tags:
                tags.append(s)
        if len(tags) > MAX_TAGS:
            _fail("too-many", "标签最多 %d 个" % MAX_TAGS)
        mask = 0
        custom = []
        for t in tags:
            if t in TAG_BITS:
                mask += 2 ** TAG_BITS.index(t)
            else:
                custom.append(bytes(_utf8_encode(t)))
        if mask:
            put(F_TAGS, _uvarint_bytes([mask]))
        for b in sorted(custom):
            put(F_CUSTOM_TAG, b)

        acc = cast.get("accuracy")
        if _js_truthy(acc):
            name = ACCURACY_ALIASES.get(acc, acc) if isinstance(acc, str) else None
            if name not in ACCURACY:
                _fail("accuracy", "反馈只能是符合、部分、不符")
            put(F_ACCURACY, _uvarint_bytes([ACCURACY.index(name) + 1]))
    return fields


def _fields_to_bytes(fields):
    out = []
    for num, data in fields:
        _write_uvarint(out, num)
        _write_uvarint(out, len(data))
        out.extend(data)
    return out


def _bytes_to_fields(data):
    """bytes -> [(num, bytes)]; checks order, duplicates and truncation."""
    fields = []
    pos = 0
    while pos < len(data):
        num, nxt = _read_uvarint(data, pos)
        length, nxt = _read_uvarint(data, nxt)
        if nxt + length > len(data):
            _fail("truncated", "数据不完整")
        value = list(data[nxt : nxt + length])
        if fields:
            prev_num, prev_bytes = fields[-1]
            if num < prev_num:
                _fail("noncanonical", "字段顺序不对")
            if num == prev_num and (num != F_CUSTOM_TAG or bytes(prev_bytes) >= bytes(value)):
                _fail("noncanonical", "字段重复")
        fields.append((num, value))
        pos = nxt + length
    return fields


def _fields_to_cast(fields):
    """[(num, bytes)] -> (cast, lossy); checks the canonical form field by field."""
    if not fields or fields[0][0] != F_METHOD:
        _fail("method", "缺少方法")

    def one(data):
        v = _read_uvarints(data)
        if len(v) != 1:
            _fail("noncanonical", "字段长度不对")
        return v[0]

    method_id = one(fields[0][1])
    spec = METHODS.get(method_id)
    if not spec:
        _fail("unsupported", "这个 PBC 来自更新的版本，请更新到最新版本", field=0)
    cast = {"method": spec["name"]}
    seen = set()
    lossy = False  # carries unknown annotations, which re-encoding drops
    tags = []

    for num, data in fields[1:]:
        if num < 64 or num >= 128:
            if num not in KNOWN_IDENTITY:
                _fail("unsupported", "这个 PBC 来自更新的版本，请更新到最新版本", field=num)
            if num not in spec["allowed"]:
                _fail("field", "这种方法不该有这个字段", field=num)
        seen.add(num)
        if num == F_TIME:
            cast["time"] = _wall_parts(_unzigzag(one(data)))
        elif num == F_OFFSET:
            v = _unzigzag(one(data))
            if v == DEFAULT_OFFSET:
                _fail("noncanonical", "写出了默认的时区偏移")
            if abs(v) > MAX_OFFSET:
                _fail("range", "时区偏移无效")
            cast["offset"] = v
        elif num == F_NUMBERS:
            v = _read_uvarints(data)
            if len(v) != 3:
                _fail("numbers", "报数必须是三个数")
            cast["numbers"] = v
        elif num == F_LONGITUDE:
            v = _unzigzag(one(data))
            if abs(v) > MAX_LONGITUDE:
                _fail("range", "经度无效")
            cast["longitude"] = v / 100
        elif num == F_LIUREN_OVERRIDES:
            v = _read_uvarints(data)
            if len(v) != 3 or v[0] > 12 or v[1] > 12 or v[2] > 2:
                _fail("overrides", "手动改动无效")
            if not v[0] and not v[1] and not v[2]:
                _fail("noncanonical", "写出了全为自动的手动改动")
            cast["overrides"] = {
                "monthGeneral": ZHI[v[0] - 1] if v[0] else None,
                "hourBranch": ZHI[v[1] - 1] if v[1] else None,
                "nobleMode": "day" if v[2] == 1 else "night" if v[2] == 2 else None,
            }
        elif num == F_QUESTION:
            cast["question"] = _check_stored_text(data, MAX_QUESTION, "备注")
        elif num == F_TAGS:
            mask = one(data)
            if not mask:
                _fail("noncanonical", "写出了空的标签")
            # unknown tag bits come from a newer version: annotation, skipped
            for i, t in enumerate(TAG_BITS):
                if (mask >> i) & 1:
                    tags.append(t)
            if mask >= 2 ** len(TAG_BITS):
                lossy = True
        elif num == F_CUSTOM_TAG:
            t = _check_stored_text(data, MAX_CUSTOM_TAG, "标签")
            if t in TAG_BITS:
                _fail("noncanonical", "自带标签应写在位图里")
            tags.append(t)
        elif num == F_ACCURACY:
            a = one(data)
            if a < 1 or a > 3:
                _fail("accuracy", "反馈无效")
            cast["accuracy"] = ACCURACY[a - 1]
        else:
            lossy = True  # unknown annotation field: skipped, and not written back
    for num in spec["required"]:
        if num not in seen:
            _fail("field", "缺少必填字段", field=num)
    if tags:
        # bitmap tags in bit order, custom tags after them
        builtin = [t for t in TAG_BITS if t in tags]
        cast["tags"] = builtin + [t for t in tags if t not in TAG_BITS]
        if len(cast["tags"]) > MAX_TAGS:
            _fail("too-many", "标签最多 %d 个" % MAX_TAGS)
    return cast, lossy


# ---------- text layer: Crockford Base32 + bech32m checksum ----------
_GEN = (0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)


def _polymod(values):
    chk = 1
    for v in values:
        top = chk >> 25
        chk = ((chk & 0x1FFFFFF) << 5) ^ v
        for i in range(5):
            if (top >> i) & 1:
                chk ^= _GEN[i]
    return chk


def _hrp_expand(hrp):
    return [ord(c) >> 5 for c in hrp] + [0] + [ord(c) & 31 for c in hrp]


def _checksum(symbols):
    mod = _polymod(_hrp_expand(HRP) + list(symbols) + [0] * 6) ^ BECH32M_CONST
    return [(mod >> (5 * (5 - i))) & 31 for i in range(CHECK_LEN)]


def _verify(symbols):
    return _polymod(_hrp_expand(HRP) + list(symbols)) == BECH32M_CONST


def _bytes_to_5(data):
    out = []
    acc = 0
    bits = 0
    for b in data:
        acc = ((acc << 8) | b) & 0xFFF
        bits += 8
        while bits >= 5:
            bits -= 5
            out.append((acc >> bits) & 31)
    if bits:
        out.append((acc << (5 - bits)) & 31)
    return out


def _five_to_bytes(symbols):
    out = []
    acc = 0
    bits = 0
    for v in symbols:
        acc = ((acc << 5) | v) & 0xFFF
        bits += 5
        if bits >= 8:
            bits -= 8
            out.append((acc >> bits) & 0xFF)
    if bits >= 5 or ((acc << (8 - bits)) & 0xFF):
        _fail("noncanonical", "PBC 末尾的补齐位不对")
    return out


def _bytes_to_text(data):
    symbols = [VERSION] + _bytes_to_5(data)
    return PREFIX + "".join(ALPHABET[v] for v in symbols + _checksum(symbols))


def normalize_input(text):
    """SPEC §8 input pre-processing: the only place for leniency."""
    s = "" if text is None else _js_string(text)
    s = unicodedata.normalize("NFKC", s).upper()
    s = "".join(c for c in s if c not in _INPUT_STRIP)
    return s.replace("O", "0").replace("I", "1").replace("L", "1")


def _locate_typo(symbols):
    """On a checksum failure, find the one position where a single change would verify. Hint only."""
    hits = []
    for i in range(len(symbols)):
        if len(hits) >= 2:
            break
        orig = symbols[i]
        for v in range(32):
            if v == orig:
                continue
            symbols[i] = v
            if _verify(symbols):
                hits.append(i)
                break
        symbols[i] = orig
    return hits[0] if len(hits) == 1 else -1


def _text_to_bytes(text):
    s = normalize_input(text)
    if s[: len(PREFIX)] != PREFIX:
        _fail("prefix", "不是 PBC")
    body = s[len(PREFIX) :]
    if _utf16_len(body) < 1 + CHECK_LEN + 1:  # JS counts UTF-16 code units
        _fail("length", "PBC 太短")
    symbols = []
    for i, ch in enumerate(body):
        v = ALPHABET.find(ch) if ch else -1
        if v < 0:
            _fail("char", "第 %d 个字符不是 PBC里会有的字符" % (len(PREFIX) + i + 1), position=len(PREFIX) + i)
        symbols.append(v)
    if not _verify(symbols):
        at = _locate_typo(list(symbols))
        if at >= 0:
            _fail("checksum", "PBC 校验不通过，可能是第 %d 个字符（不算连字符）抄错了" % (len(PREFIX) + at + 1), position=len(PREFIX) + at)
        _fail("checksum", "PBC 校验不通过，可能抄错了", position=-1)
    if symbols[0] != VERSION:
        _fail("version", "这个 PBC 来自更新的版本，请更新到最新版本")
    return _five_to_bytes(symbols[1 : len(symbols) - CHECK_LEN])


# ---------- public API ----------
def encode(cast, options=None, identity=False):
    """cast -> canonical code (no separators). ``identity=True`` encodes the cast itself only, no annotations."""
    if isinstance(options, dict):
        identity = identity or _js_truthy(options.get("identity"))
    elif options is not None:
        identity = identity or bool(options)
    return _bytes_to_text(_fields_to_bytes(_cast_to_fields(cast, bool(identity))))


def decode(text):
    """code -> {"cast", "code", "identity"}. Anything non-canonical or unknown raises CastCodeError."""
    data = _text_to_bytes(text)
    fields = _bytes_to_fields(data)
    cast, lossy = _fields_to_cast(fields)
    code = encode(cast)
    # With unknown annotations the code is shorter than the input (they are dropped), as the spec requires;
    # otherwise the input must already be canonical (a final check on top of the field-by-field checks).
    if not lossy and normalize_input(text) != code:
        _fail("noncanonical", "PBC 不是规范写法")
    return {"cast": cast, "code": code, "identity": encode(cast, identity=True)}


def identity_of(text):
    """Identity code only: use it to tell whether two codes are the same cast."""
    return decode(text)["identity"]


def read_collection(text):
    """Read a collection (SPEC §13): one code per line; blank lines and lines starting with # are skipped.

    Returns one dict per code: {line, text, cast, code, identity}, or {line, text, error} for a line
    that fails to decode. A bad line does not affect the others.
    """
    s = "" if text is None else _js_string(text)
    if s.startswith("﻿"):
        s = s[1:]
    out = []
    for i, raw in enumerate(re.split(r"\r\n|\r|\n", s)):
        t = _js_trim(raw)
        if not t or t[0] in ("#", "＃"):
            continue
        try:
            r = decode(t)
        except Exception as err:  # noqa: BLE001 — like the reference, never let one line stop the rest
            out.append({"line": i + 1, "text": t, "error": err})
        else:
            out.append({"line": i + 1, "text": t, "cast": r["cast"], "code": r["code"], "identity": r["identity"]})
    return out


def format(code, group=None):  # noqa: A001 — same name as the JS API
    """Display form: a hyphen every 5 characters."""
    n = group or 5
    s = _js_string(code)
    return "-".join(s[i : i + n] for i in range(0, len(s), n))


# Compact form for WeChat mini-program codes (scene, <= 32 chars): base64url of the identity bytes,
# no prefix, no checksum.
_B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"


def to_scene(cast):
    data = _fields_to_bytes(_cast_to_fields(cast, True))
    out = []
    for i in range(0, len(data), 3):
        chunk = data[i : i + 3] + [0, 0]
        n = (chunk[0] << 16) | (chunk[1] << 8) | chunk[2]
        chars = min(4, -(-((len(data) - i) * 8) // 6))
        for k in range(chars):
            out.append(_B64[(n >> (18 - 6 * k)) & 63])
    return "".join(out)


def from_scene(scene):
    s = _js_string(scene) if _js_truthy(scene) else ""
    if _utf16_len(s) % 4 == 1:
        _fail("length", "小程序码参数无效")
    data = []
    for i in range(0, len(s), 4):
        chunk = s[i : i + 4]
        n = 0
        for k in range(4):
            v = _B64.find(chunk[k]) if k < len(chunk) else 0
            if v < 0:
                _fail("char", "小程序码参数无效")
            n = (n << 6) | v
        for k in range(len(chunk) - 1):
            data.append((n >> (16 - 8 * k)) & 0xFF)
    fields = _bytes_to_fields(data)
    if any(num >= 64 for num, _ in fields):
        _fail("noncanonical", "小程序码参数里不能有附注")
    cast, _ = _fields_to_cast(fields)
    # non-zero padding bits and the like do not survive re-encoding: reject them too
    if to_scene(cast) != s:
        _fail("noncanonical", "小程序码参数不是规范写法")
    return cast
