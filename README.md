# pbcode

[中文](README.zh.md) · [Specification](SPEC.md) · [规范](SPEC.zh.md)

**One line of text that is one divination cast.** Paste it anywhere — a chat, a note, a QR code — and any program that speaks PBC lays out exactly the same chart.

```text
PB100-0G208-5VV2D-BC8D0-C1G62-0510Q-D68
```

That is a Meihua Yishu (梅花易数) cast from 10 December 2026, 14:03:27, UTC+8, numbers 3, 8, 5. [Open it in PBlossom →](https://wjsgzz.github.io/PBlossom/?pbc=PB1000G2085VV2DBC8D0C1G620510QD68)

Divination apps tend to keep casts in their own formats, so usually the only thing that travels is a screenshot. PBC is an open format for the cast itself, so casts can move between apps, AI tools and people.

## What it gives you

- **Exact.** The code holds the inputs — method, wall-clock time, UTC offset, numbers, longitude, overrides — not a rendering. The chart is recomputed, so the code never goes stale.
- **One cast, one code.** Canonical encoding means the same inputs always give the same code: use it as a key, deduplicate by it.
- **Safe to hand-copy.** Crockford Base32 plus a bech32m checksum: up to 4 mistyped characters are always caught in codes of up to 89 characters, and the decoder points to the likely wrong one instead of guessing.
- **Built to last.** Field numbers are add-only, unknown annotations are skipped, unknown identity fields stop the decoder. Every code issued today decodes the same way forever.
- **Small.** One dependency-free file, under 600 lines.

Supported today: Meihua Yishu (梅花易数), Xiao Liuren (小六壬), Da Liuren (大六壬). Optional annotations: the question, up to 3 tags, feedback.

Many casts go in a **collection** — a plain text file, one code per line, `#` for notes ([SPEC §13](SPEC.md#13-collections)) — so case libraries can be shared, merged and studied in bulk.

## Quick start

```bash
npm install @wjsgzz/pbcode
```

```js
const pbc = require('@wjsgzz/pbcode')

const code = pbc.encode({
  method: 'meihua',
  time: { y: 2026, mo: 12, d: 10, h: 14, mi: 3, s: 27 }, // wall-clock time
  numbers: [3, 8, 5],
})
pbc.format(code) // 'PB100-0G208-5VV2D-BC8D0-C1G62-0510Q-D68'

pbc.decode('pb100-0g208-5vv2d-bc8d0-c1g62-0510q-d68').cast
// { method: 'meihua', time: { y: 2026, mo: 12, d: 10, h: 14, mi: 3, s: 27 }, numbers: [3, 8, 5] }
```

Not using npm? Copy [`index.js`](index.js); it is plain CommonJS with TypeScript types in [`index.d.ts`](index.d.ts).

## Another language

Follow [SPEC.md](SPEC.md) and run the JSON vectors in [`test/`](test/): 10 fixed codes, 18 that must be rejected, 1 that must be skipped. If it passes them, it speaks PBC.

A Python port lives in [`python/`](python/). It passes the same vectors and agrees with the JavaScript version on thousands of random casts and corrupted codes.

## Used by

- [PBlossom](https://github.com/WJSGZZ/PBlossom) — Meihua and Liuren charts on the web. Copy PBC, share links and QR codes on exported images all carry PBC.

Building something that reads or writes PBC? Open an issue and it goes on this list. New methods (Liuyao, Qimen Dunjia, …) and new fields are registered through issues too.

## Development

```bash
npm test
```

`index.js` is synced from PBlossom's source, where it runs in production; fixes land there first.

## License

MIT
