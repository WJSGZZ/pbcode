// Checks the reference implementation against the language-neutral vectors in this folder,
// and checks that the tables in SPEC.md / SPEC.zh.md list exactly these codes.
const assert = require('assert')
const fs = require('fs')
const path = require('path')
const pbc = require('..')

const read = (f) => JSON.parse(fs.readFileSync(path.join(__dirname, f), 'utf8'))
const { vectors } = read('vectors.json')
const { cases: invalid } = read('invalid.json')
const { cases: skip } = read('skip.json')

vectors.forEach((v) => {
  assert.strictEqual(pbc.encode(v.input), v.code, `encode changed: ${v.id}`)
  const back = pbc.decode(v.code)
  assert.strictEqual(back.code, v.code, v.id)
  assert.strictEqual(back.identity, v.identity, v.id)
  assert.strictEqual(pbc.encode(back.cast), v.code, `round trip: ${v.id}`)
  assert.strictEqual(pbc.format(v.code), v.display, v.id)
  assert.strictEqual(pbc.decode(v.display.toLowerCase()).code, v.code, `display form, lowercase: ${v.id}`)
  assert.strictEqual(Buffer.from(pbc._internal.textToBytes(v.code)).toString('hex'), v.hex, `bytes: ${v.id}`)
})

invalid.forEach((c) => {
  assert.throws(() => pbc.decode(c.code), (e) => e instanceof pbc.CastCodeError && e.code === c.error, `must reject: ${c.id}`)
})

skip.forEach((c) => {
  assert.strictEqual(pbc.decode(c.code).code, c.reencoded, c.id)
})

// Collection (SPEC §13): comments, blank lines, BOM, CRLF, display form, lowercase, a duplicate cast, one bad line.
const col = pbc.readCollection(fs.readFileSync(path.join(__dirname, 'collection.pbc'), 'utf8'))
assert.deepStrictEqual(col.map((r) => r.line), [3, 5, 6, 7, 8], 'collection line numbers')
assert.strictEqual(col[0].code, vectors[0].code)
assert.strictEqual(col[1].code, vectors[2].code)
assert.strictEqual(col[2].identity, col[0].identity, 'annotated copy is the same cast')
assert.ok(col[3].error instanceof pbc.CastCodeError && col[3].error.code === 'checksum', 'bad line reported, not thrown')
assert.strictEqual(col[4].code, vectors[3].code)

// The spec tables must list exactly the vector codes, in order.
const codes = vectors.map((v) => v.code)
;[['SPEC.md', '### 10.1', '### 10.2'], ['SPEC.zh.md', '### 10.1', '### 10.2']].forEach(([file, from, to]) => {
  const text = fs.readFileSync(path.join(__dirname, '..', file), 'utf8')
  const section = text.slice(text.indexOf(from), text.indexOf(to))
  assert.deepStrictEqual([...section.matchAll(/`(PB1[0-9A-Z]+)`/g)].map((m) => m[1]), codes, `${file} §10.1 out of sync`)
  assert.ok(text.includes('00 01 01 01 05 de c4 d5 b1 0d 03 03 03 08 05'), `${file} §9 bytes out of sync`)
})

console.log(`pbcode: ${vectors.length} vectors, ${invalid.length} rejections, ${skip.length} skip case, collection — all pass`)
