# PBC format, version 1

[中文](SPEC.zh.md)

A PBC (PBCode, 卦码 in Chinese) is a **permanent, unique, self-describing identifier for a divination cast**. Given the code, any program at any time can lay out exactly the same chart.

```text
PB100-0G208-5VV2D-BC8D0-C1G62-0510Q-D68
```

That line is one cast: Meihua Yishu (梅花易数, Plum Blossom numerology), cast on 10 December 2026 at 14:03:27, UTC+8, with the numbers 3, 8, 5. Open `https://wjsgzz.github.io/PBlossom/?pbc=PB1000G2085VV2DBC8D0C1G620510QD68` and PBlossom lays it out.

- **Status:** format version 1, frozen. Every code already issued will decode to the same meaning in all future versions.
- **Reference implementation:** [`index.js`](index.js) — one file, no dependencies, MIT. It is the code PBlossom itself runs.
- **Test vectors:** [`test/`](test/), as JSON that any language can read. `npm test` checks them.

The Chinese and English documents describe the same format. Where they ever disagree, the test vectors decide.

## 1. Scope

**A code records what the cast is, never how to read it.**

| In the code | Not in the code |
|---|---|
| Method, cast time, UTC offset, numbers, longitude, Da Liuren overrides (identity) | Hexagram names, chart, verdict, scores, timing: all recomputed from the inputs |
| Question, tags, feedback (optional annotations) | Rule versions, interpretations: those belong to each program and reader |

Different programs, or different versions of one program, may read the same code differently. They must all lay out the same chart.

Principles:

1. **One cast, one code.** The same inputs always produce the same code, so a code can be a primary key and a duplicate check.
2. **Add, never change.** New methods, inputs and annotations get new numbers. Old codes keep their meaning forever.
3. **Strict decoding.** Anything non-canonical is rejected, never repaired. The decoder enforces canonical form; it does not trust the encoder.
4. **Lenient input.** Full-width characters, look-alike letters and separators from copying or hand-typing are handled in one fixed pre-processing step (§8), and nowhere else.

## 2. Layers

```text
text     PB + version + Crockford Base32 payload + 6-symbol bech32m checksum   read, copy, QR
binary   field stream: number, length, value, in ascending field order         extensible
meaning  field registry: what each number means                                add-only
```

## 3. Binary layer

### 3.1 Unsigned varints

- 7 data bits per byte, high bit set when more bytes follow, least significant group first — the same as protobuf and multiformats unsigned-varint.
- **Minimal encoding is required.** Apart from the value 0 itself, the last byte must not be `0x00`; `0x80 0x00` is rejected.
- At most 9 bytes, and the value must be a JavaScript safe integer (≤ 2⁵³−1).
- Signed integers are zigzag-mapped first: 0→0, −1→1, 1→2, −2→3, …

### 3.2 Fields

```text
field   = number(uvarint) length(uvarint) value(length bytes)
payload = field field field …
```

- Every field carries its length, so an unknown field can be skipped whole.
- Field numbers are **strictly increasing**; repeats or descending order are rejected. The single exception is field 66 (§4.2).

### 3.3 Field number ranges

| Numbers | Kind | Decoder that does not know it |
|---|---|---|
| 0–47 | identity | **rejects** and asks the user to update |
| 48–63 | identity, experimental or private | same; never in published codes |
| 64–111 | annotation | skips it |
| 112–127 | annotation, experimental or private | skips it |
| ≥ 128 | reserved | rejects |

This is PNG's critical/ancillary chunk idea expressed as number ranges: information that changes the chart must stop an old decoder; information that doesn't can be ignored.

### 3.4 Canonical form

Encoders must produce it and decoders must check it:

1. Field numbers strictly increasing.
2. Every uvarint minimal.
3. Fields equal to their default are omitted; a code that writes a default is rejected.
4. No floating point. Longitude and offset are fixed-point integers.
5. Text is valid UTF-8, already Unicode NFC, non-empty, with no leading or trailing whitespace.
6. Unknown annotation fields are skipped on decode and **dropped on re-encode**. Otherwise one cast would end up with two codes depending on which program last touched it.

The **identity code** is the code built from identity fields only (numbers < 64). The **full code** adds the annotations. To decide whether two codes are the same cast, compare identity codes.

## 4. Registry

### 4.1 Identity fields

| # | Name | Type | Default | Notes |
|---|---|---|---|---|
| 0 | method | uvarint | required, must come first | see §4.3 |
| 1 | time | zigzag, seconds | required | The **local wall-clock time** the user saw, counted as seconds since 1970-01-01 00:00:00 with no time-zone conversion. Proleptic Gregorian calendar, astronomical year numbering (there is a year 0). The format puts no limit on the year; a charting engine that can't handle a year reports that itself |
| 2 | offset | zigzag, minutes east of UTC | +480 (UTC+8) | An offset, not a zone name, so a cast never changes when the tz database does. Range ±1080. Wall times during China's 1986–1991 daylight saving use +540 |
| 3 | numbers | 3 uvarints | none | Three numbers for Meihua or Xiao Liuren, exactly as given, not reduced. Meihua writes them even when they were the time-derived defaults: the Meihua chart depends only on these three numbers |
| 4 | longitude | zigzag, 0.01° | none (no true solar time) | East positive, range ±180° |
| 5 | liuren-overrides | 3 uvarints: month general, hour branch, noble | none (all automatic) | Month general and hour branch: 0 automatic, 1–12 for 子 through 亥. Noble: 0 automatic, 1 day, 2 night. If all three are 0 the field is omitted |
| 6–47 | unassigned | | | |

### 4.2 Annotation fields

| # | Name | Type | Notes |
|---|---|---|---|
| 64 | question | UTF-8 text | At most 30 Unicode characters after NFC |
| 65 | tags | uvarint bitmap | Bit 0 感情 love, 1 事业 career, 2 钱财 money, 3 健康 health, 4 学业 study, 5 出行 travel, 6 寻物 lost item. New built-in tags take new bits. A zero bitmap is not written. Unknown high bits are skipped, like unknown annotation fields |
| 66 | custom-tag | UTF-8 text, repeatable | At most 8 characters each, and at most 3 tags in total together with field 65. Built-in tags must go in the bitmap, not here. Repeated 66 fields are the one exception to strict ordering: they are sorted by UTF-8 bytes, strictly increasing |
| 67 | feedback | uvarint | 1 符合 matched, 2 部分 partly, 3 不符 did not match. Omitted when there is none. (The API calls it `accuracy`.) |
| 68 | reserved | | For a future external timestamp proving a reading was recorded before the event. Not implemented |
| 69–111 | unassigned | | |

Renamed, not redefined: bit 2 was called 财运 and the field-67 values were 挺准, 半准, 不准 until 2026-12-10. The meanings never changed; encoders accept the old names and produce the same codes.

### 4.3 Methods

| # | Method | Required identity fields | Optional identity fields |
|---|---|---|---|
| 0 | reserved, never used | | |
| 1 | Meihua Yishu 梅花易数 | 1 time, 3 numbers | 2 offset |
| 2 | Xiao Liuren 小六壬 | 1 time | 2 offset, 3 numbers |
| 3 | Da Liuren 大六壬 | 1 time | 2 offset, 4 longitude, 5 overrides |
| 4+ | unassigned — e.g. Liuyao, Qimen Dunjia | | |

An identity field that the method does not use is rejected.

### 4.4 Registry rules

- Once published, a field or method number never changes meaning.
- Retired numbers are marked retired and **never reassigned**.
- When adding a field, ask one question: without it, could the chart come out differently? If yes, it is an identity field; if no, an annotation.

## 5. Versions

The `1` in `PB1` is the **format version**. It fixes the binary syntax (§3), the alphabet and the checksum (§6).

- New methods and fields are registered, not versioned.
- Only a change to the binary syntax or the checksum moves the format to `PB2`. A decoder that doesn't know a version rejects it.
- Codes carry no "rule version". The same code is the same cast everywhere; different readings of it are expected.

## 6. Text layer

### 6.1 Structure

```text
canonical: PB + symbols (version, payload, 6 checksum symbols), uppercase, no separators
display:   a hyphen every 5 characters, e.g. PB100-0G208-5VV2D-…
```

- Alphabet: **Crockford Base32**, `0123456789ABCDEFGHJKMNPQRSTVWXYZ` (no I, L, O or U). Each character is a symbol value 0–31.
- The first symbol is the format version (`1`).
- Payload: the byte stream read 5 bits at a time, most significant first. The last group is padded with zero bits; **non-zero padding is rejected**.
- Hyphens are layout only. Store and compare canonical codes.

### 6.2 Checksum

The last 6 symbols are a **bech32m BCH checksum**: the BIP-173 generator with the BIP-350 constant `0x2bc830a3`, computed over the human-readable part `pb` expanded as in BIP-173, followed by the version symbol and the payload symbols.

Why bech32m and not CRC-16: people mistype characters, not bits. bech32m guarantees detection of any 4 or fewer character errors when the whole string is at most 89 characters, and misses a random error about once in a billion. CRC-16 gives no guarantee for two errors far apart and misses about once in 65,000. Longer full codes keep the one-in-a-billion rate but lose the 4-error guarantee.

## 7. Links and QR codes

### 7.1 Web link

```text
https://wjsgzz.github.io/PBlossom/?pbc=<canonical code>
```

Opening it lays out the cast and saves it to the visitor's local history. QR codes on PBlossom's exported images use `?qr=<code>` instead; it does the same and only marks the visit as a scan.

### 7.2 QR codes

Codes use only uppercase letters, digits and `-`, all inside the QR **alphanumeric mode** character set. Encode the URL part as bytes and the code as a separate alphanumeric segment: fewer modules, easier to scan when printed small.

### 7.3 Compact form

Where characters are very tight (for example the 32-character `scene` of a WeChat Mini Program code), use the **base64url of the identity bytes**, with no prefix, version or checksum (the QR code has its own error correction) and never any annotation. Decoding must re-encode to the identical string, or it is rejected.

## 8. Input pre-processing — the only place for leniency

Before decoding, in order:

1. Unicode NFKC, which folds full-width letters, digits and spaces.
2. Uppercase.
3. Remove whitespace, every kind of hyphen and dash, and zero-width characters.
4. Read `O` as `0`, and `I` and `L` as `1`.
5. Find `PB` and verify the checksum. On failure, **point to the likely wrong character but never correct it** — a "corrected" code could be a different valid cast.
6. Read the version and the bytes, and check every rule in §3.4.

## 9. Worked example

The code at the top: Meihua Yishu, 2026-12-10 14:03:27, UTC+8, numbers 3, 8, 5.

| Field | Meaning | Bytes (hex) |
|---|---|---|
| 0 method | 1 = Meihua | `00 01 01` |
| 1 time | 1796911407 s, zigzag 3593822814 | `01 05 de c4 d5 b1 0d` |
| 2 offset | +480 is the default, omitted | |
| 3 numbers | 3, 8, 5 | `03 03 03 08 05` |

Each row is number, length, value. Together:

```text
00 01 01 01 05 de c4 d5 b1 0d 03 03 03 08 05
```

The version symbol `1`, then the bytes read 5 bits at a time as `000G2085VV2DBC8D0C1G6205`, then the checksum `10QD68`, behind `PB`:

```text
PB1000G2085VV2DBC8D0C1G620510QD68
```

Add the question 这次面试能不能过 ("will this interview go well"), the tag 事业 (career) and the feedback 部分 (partly), and the full code grows while the identity code stays the same:

```text
PB1000G2085VV2DBC8D0C1G620580CEHFWSWTPA3TCXMBMAZ5F8GEYY9E4DX21VVT5ZGX0G20J30410S4WA6C
```

## 10. Test vectors

### 10.1 Fixed vectors

Every implementation must encode each input to exactly this code and decode it back. First produced on 2026-12-10, frozen forever. Times are wall-clock; offset is UTC+8 unless stated. The machine-readable version, with identity codes, display forms and bytes, is [`test/vectors.json`](test/vectors.json).

| Input | Code |
|---|---|
| Meihua, 2026-12-10 14:03:27, numbers 3, 8, 5 | `PB1000G2085VV2DBC8D0C1G620510QD68` |
| Same, with a question, tag 事业 and feedback 部分 | `PB1000G2085VV2DBC8D0C1G620580CEHFWSWTPA3TCXMBMAZ5F8GEYY9E4DX21VVT5ZGX0G20J30410S4WA6C` |
| Da Liuren, 2026-12-10 23:15:00, longitude 120.86°, month general 丑, noble night | `PB1000G6085X34XKC8D0G1YSF010M1G4002V60FCS` |
| Xiao Liuren, 2026-02-17 00:30:00, by time | `PB1000G4085J3D9V68DKQREZ0` |
| Xiao Liuren, same time, numbers 7, 0, 12345 | `PB1000G4085J3D9V68D0C20E05SC0J6DQJN` |
| Da Liuren, 1988-07-01 10:00:00, offset +540 (daylight saving) | `PB1000G6085R25DQB04081BG20REKEHY` |
| Meihua, 501 BC (astronomical −500) 03-01 06:00, numbers 1, 2, 3 | `PB1000G2086QZNF7PE40G1G60820C53HZ0N` |
| Meihua, year 0 02-29 12:00, numbers 0, 0, 0 | `PB1000G2086ZYNB14PF0C1G6000008PH8NM` |
| Da Liuren, 2000-01-01 00:00, longitude −73.99°, month general 亥, hour branch 子, noble day | `PB1000G6085G27EN1G70G1CTWR50C60208HXFWB4` |
| Xiao Liuren, 2026-05-05 05:05:05, tags 考研, 寻物, 感情 | `PB1000G4085GBNCQ7RD840M2GG6X2087SX0JG5D48MH` |

### 10.2 Must reject

Non-minimal uvarint, repeated field, descending fields, a default written out, non-zero padding, text not in NFC or with surrounding whitespace, a question over 30 characters, more than 3 tags, a built-in tag written as a custom tag, an unknown identity field, a reserved field number, a field the method doesn't use, a missing required field, a bad checksum, an unknown version. Each has a concrete code in [`test/invalid.json`](test/invalid.json).

### 10.3 Must skip

An unregistered field in the annotation range: decoding succeeds with everything else intact, and re-encoding drops the field. See [`test/skip.json`](test/skip.json).

## 11. Privacy

- A code holds the exact cast time and, for Da Liuren, possibly a longitude — together they can say where someone was and when. Longitude is kept only to the 0.01° charting needs.
- Full codes carry the question, tags and feedback. **Anything sent to other people uses the identity code**: PBlossom's share links and export-image QR codes carry only the cast, while Copy PBC and export-all keep everything for the owner's backups. Other implementations should split by purpose the same way rather than ask users each time.
- Before publishing a collection for research, drop questions and custom tags (they can name people or private matters) and note lines; keep the cast, built-in tags and feedback.
- A code is not a secret. Anyone can make one; never use it as a credential.

## 12. Using it

```bash
npm install @wjsgzz/pbcode
```

```js
const pbc = require('@wjsgzz/pbcode')

// time is wall-clock time
const code = pbc.encode({ method: 'meihua', time: { y: 2026, mo: 12, d: 10, h: 14, mi: 3, s: 27 }, numbers: [3, 8, 5] })
pbc.format(code)          // 'PB100-0G208-5VV2D-BC8D0-C1G62-0510Q-D68'

// lenient input, strict decoding: anything non-canonical throws CastCodeError
const { cast, code: canonical, identity } = pbc.decode('pb100-0g208-5vv2d-bc8d0-c1g62-0510q-d68')
pbc.identityOf(a) === pbc.identityOf(b)   // same cast?
```

A cast object has `method` (`meihua`, `xiaoliuren`, `liuren`), `time` (`{ y, mo, d, h, mi, s }`, wall-clock), `offset` (minutes, default 480), `numbers`, `longitude` (degrees), `overrides` (`{ monthGeneral, hourBranch, nobleMode }`), `question`, `tags` and `accuracy` (feedback: `符合`, `部分`, `不符`). Full types are in [`index.d.ts`](index.d.ts).

`CastCodeError` has a `code` (`checksum`, `noncanonical`, `unsupported`, …). For a checksum failure it may also have `position`, the likely mistyped character. Its messages are in Chinese, written for end users.

To implement PBC in another language, follow §3–§8 and run the JSON vectors in [`test/`](test/). To register a new method or field, open an issue.

## 13. Collections

Many casts together make a collection: worked examples from the classics, your own recorded readings, cases someone else gathered. All of them can live in one kind of file, be merged and imported, and be studied in bulk.

```text
# Worked examples from the Meihua Yishu (illustration)
PB100-0G208-5VV2D-BC8D0-C1G62-0510Q-D68

# Readings, 2026
PB1000G6085X34XKC8D0G1YSF010M1G4002V60FCS
```

- Plain text, UTF-8, optional BOM; LF, CRLF or CR line endings.
- One code per line, canonical or display form; surrounding whitespace is ignored.
- Blank lines are ignored. A line whose first non-whitespace character is `#` is a note for people and is skipped. Notes take a whole line; they cannot follow a code.
- Suggested extension `.pbc`; `.txt` is fine.
- Order is file order.
- The same cast (same identity code) may appear more than once. When merging, deduplicate by identity code; how to combine annotations is up to the program.
- A line that fails to decode affects only itself: report its line number and read the rest.

The reference implementation's `readCollection(text)` reads by these rules, returning `{ line, text, cast, code, identity }` for each code and `{ line, text, error }` for a line that fails. See [`test/collection.pbc`](test/collection.pbc).

PBlossom's "export all records" produces a collection, which can be imported back.

## References

- Crockford Base32: https://www.crockford.com/base32.html
- BIP-173 (bech32), BIP-350 (bech32m): https://github.com/bitcoin/bips
- RFC 4648 §3.3, §3.5 (non-alphabet characters, padding bits): https://www.rfc-editor.org/rfc/rfc4648.html
- RFC 8949 §4.2 (deterministic CBOR): https://www.rfc-editor.org/rfc/rfc8949.html
- PNG critical and ancillary chunks: https://www.w3.org/TR/png-3/
- Protobuf serialization is not canonical: https://protobuf.dev/programming-guides/serialization-not-canonical/
- multiformats unsigned-varint: https://github.com/multiformats/unsigned-varint
- RFC 9557 (offsets versus time-zone names)
- tzdb `asia`, Asia/Shanghai (1986–1991 daylight saving): https://github.com/eggert/tz
- UAX #15 (Unicode normalization): https://unicode.org/reports/tr15/
- WeChat getUnlimitedQRCode (32-character scene): https://developers.weixin.qq.com/miniprogram/dev/server/API/qrcode-link/qr-code/api_getunlimitedqrcode.html
