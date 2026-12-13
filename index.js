// PBC（PBCode，卦码）：一卦的永久、唯一标识。规范与样例见 https://github.com/WJSGZZ/pbcode（SPEC.zh.md）。
// 只记“这一卦是什么”（起卦参数），不记“怎么解”；问事、标签、反馈（原名应验）是可选附注。
// 本文件里的字段号、方法号、标签位一经发布永不改含义，只能往后加。

const VERSION = 1
const HRP = 'pb'
const PREFIX = 'PB'
const ALPHABET = '0123456789ABCDEFGHJKMNPQRSTVWXYZ' // Crockford Base32
const BECH32M_CONST = 0x2bc830a3
const CHECK_LEN = 6
const MAX_UVARINT_BYTES = 9

// 方法登记表（§3.3）
// 按名字查的表不带原型：否则标签叫 toString、方法叫 constructor 时会查到对象自带的函数（Python 移植时发现）
function lookup(o) { return Object.assign(Object.create(null), o) }

const METHODS = {
  1: { name: 'meihua', required: [1, 3], allowed: [1, 2, 3] },
  2: { name: 'xiaoliuren', required: [1], allowed: [1, 2, 3] },
  3: { name: 'liuren', required: [1], allowed: [1, 2, 4, 5] },
}
const METHOD_ID = lookup({ meihua: 1, xiaoliuren: 2, liuren: 3 })

// 字段号（§3.1、§3.2）
const F = { METHOD: 0, TIME: 1, OFFSET: 2, NUMBERS: 3, LONGITUDE: 4, LIUREN_OVERRIDES: 5, QUESTION: 64, TAGS: 65, CUSTOM_TAG: 66, ACCURACY: 67 }
const KNOWN_IDENTITY = [0, 1, 2, 3, 4, 5]
const DEFAULT_OFFSET = 480
const MAX_OFFSET = 18 * 60
const MAX_LONGITUDE = 18000
const MAX_QUESTION = 30
const MAX_CUSTOM_TAG = 8
const MAX_TAGS = 3
// 标签位的永久顺序，不随 tags.js 的展示顺序变
// 第 2 位原名“财运”，2026-12-10 改名“钱财”，位的含义不变；编码时旧名照样落在第 2 位
const TAG_BITS = ['感情', '事业', '钱财', '健康', '学业', '出行', '寻物']
const TAG_ALIASES = lookup({ 财运: '钱财' })
// 反馈（原名应验）：第 1、2、3 值依次是符合、部分、不符（原为挺准、半准、不准，2026-12-10 改名，含义不变）
const ACCURACY = ['符合', '部分', '不符']
const ACCURACY_ALIASES = lookup({ 挺准: '符合', 半准: '部分', 不准: '不符' })
const ZHI = ['子', '丑', '寅', '卯', '辰', '巳', '午', '未', '申', '酉', '戌', '亥']

class CastCodeError extends Error {
  constructor(code, message, extra) {
    super(message)
    this.name = 'CastCodeError'
    this.code = code
    if (extra) Object.assign(this, extra)
  }
}
const fail = (code, message, extra) => { throw new CastCodeError(code, message, extra) }

// ---------- 整数 ----------
function isUint(n) { return Number.isSafeInteger(n) && n >= 0 }
function zigzag(n) {
  if (!Number.isSafeInteger(n)) fail('range', '整数超出范围')
  return n >= 0 ? n * 2 : -n * 2 - 1
}
function unzigzag(v) { return v % 2 === 0 ? v / 2 : -(v + 1) / 2 }

function writeUvarint(out, n) {
  if (!isUint(n)) fail('range', '整数超出范围')
  while (n >= 0x80) { out.push((n % 0x80) + 0x80); n = Math.floor(n / 0x80) }
  out.push(n)
}
function readUvarint(bytes, pos) {
  let value = 0
  let scale = 1
  for (let i = 0; i < MAX_UVARINT_BYTES; i++) {
    if (pos + i >= bytes.length) fail('truncated', '数据不完整')
    const b = bytes[pos + i]
    value += (b & 0x7f) * scale
    if (!Number.isSafeInteger(value)) fail('range', '整数超出范围')
    if (b < 0x80) {
      if (i > 0 && b === 0) fail('noncanonical', '整数不是最短写法')
      return { value, next: pos + i + 1 }
    }
    scale *= 0x80
  }
  fail('range', '整数过长')
}
// 值里只能恰好装着若干个 uvarint
function readUvarints(bytes) {
  const out = []
  let pos = 0
  while (pos < bytes.length) { const r = readUvarint(bytes, pos); out.push(r.value); pos = r.next }
  return out
}
function uvarintBytes(list) { const out = []; list.forEach((n) => writeUvarint(out, n)); return out }

// ---------- 文字 ----------
function nfc(s) { return typeof s.normalize === 'function' ? s.normalize('NFC') : s }
function utf8Encode(str) {
  const out = []
  for (const ch of str) {
    const c = ch.codePointAt(0)
    if (c >= 0xd800 && c <= 0xdfff) fail('text', '文字里有无效字符')
    if (c < 0x80) out.push(c)
    else if (c < 0x800) out.push(0xc0 | (c >> 6), 0x80 | (c & 63))
    else if (c < 0x10000) out.push(0xe0 | (c >> 12), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63))
    else out.push(0xf0 | (c >> 18), 0x80 | ((c >> 12) & 63), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63))
  }
  return out
}
function utf8Decode(bytes) {
  let s = ''
  let i = 0
  while (i < bytes.length) {
    const b = bytes[i]
    let n, c, min
    if (b < 0x80) { n = 0; c = b; min = 0 } else if (b >= 0xc2 && b < 0xe0) { n = 1; c = b & 31; min = 0x80 } else if (b >= 0xe0 && b < 0xf0) { n = 2; c = b & 15; min = 0x800 } else if (b >= 0xf0 && b < 0xf5) { n = 3; c = b & 7; min = 0x10000 } else fail('text', '文字不是合法 UTF-8')
    for (let k = 1; k <= n; k++) {
      const x = bytes[i + k]
      if (x === undefined || (x & 0xc0) !== 0x80) fail('text', '文字不是合法 UTF-8')
      c = c * 64 + (x & 63)
    }
    if (c < min || c > 0x10ffff || (c >= 0xd800 && c <= 0xdfff)) fail('text', '文字不是合法 UTF-8')
    s += String.fromCodePoint(c)
    i += n + 1
  }
  return s
}
function charCount(s) { return Array.from(s).length }
function cleanText(s, max, what) {
  const t = nfc(String(s == null ? '' : s).trim())
  if (charCount(t) > max) fail('too-long', `${what}超过 ${max} 字`, { limit: max })
  return t
}
function checkStoredText(bytes, max, what) {
  const s = utf8Decode(bytes)
  if (!s) fail('noncanonical', `${what}为空`)
  if (nfc(s) !== s) fail('noncanonical', `${what}不是规范的 Unicode 写法`)
  if (s !== s.trim()) fail('noncanonical', `${what}首尾有空白`)
  if (charCount(s) > max) fail('too-long', `${what}超过 ${max} 字`, { limit: max })
  return s
}
function compareBytes(a, b) {
  for (let i = 0; i < Math.min(a.length, b.length); i++) if (a[i] !== b[i]) return a[i] - b[i]
  return a.length - b.length
}

// ---------- 时间：本地钟面时间 ↔ 1970-01-01 00:00:00 起的秒数（前推格里历，有公元 0 年） ----------
function wallSeconds(t) {
  const { y, mo, d, h = 0, mi = 0, s = 0 } = t || {}
  if (![y, mo, d, h, mi, s].every(Number.isInteger)) fail('time', '开始时间无效')
  const date = new Date(0)
  date.setUTCFullYear(y, mo - 1, d)
  date.setUTCHours(h, mi, s, 0)
  const ms = date.getTime()
  const back = wallParts(ms / 1000)
  if (!Number.isFinite(ms) || back.y !== y || back.mo !== mo || back.d !== d || back.h !== h || back.mi !== mi || back.s !== s) fail('time', '开始时间无效')
  return ms / 1000
}
function wallParts(sec) {
  const date = new Date(sec * 1000)
  if (!Number.isFinite(date.getTime())) fail('time', '开始时间无效')
  return { y: date.getUTCFullYear(), mo: date.getUTCMonth() + 1, d: date.getUTCDate(), h: date.getUTCHours(), mi: date.getUTCMinutes(), s: date.getUTCSeconds() }
}

// ---------- 二进制层 ----------
// cast → 字段表 [{num, bytes}]，已按规范形式排好
function castToFields(cast, identityOnly) {
  if (!cast || typeof cast !== 'object') fail('input', '缺少卦的信息')
  const methodId = METHOD_ID[cast.method]
  if (!methodId) fail('method', '不认识的方法')
  const spec = METHODS[methodId]
  const fields = []
  const put = (num, bytes) => fields.push({ num, bytes })

  put(F.METHOD, uvarintBytes([methodId]))
  put(F.TIME, uvarintBytes([zigzag(wallSeconds(cast.time))]))

  const offset = cast.offset == null ? DEFAULT_OFFSET : cast.offset
  if (!Number.isInteger(offset) || Math.abs(offset) > MAX_OFFSET) fail('range', '时区偏移无效')
  if (offset !== DEFAULT_OFFSET) put(F.OFFSET, uvarintBytes([zigzag(offset)]))

  if (cast.numbers != null) {
    if (spec.allowed.indexOf(F.NUMBERS) < 0) fail('field', '这种方法不用报数')
    const nums = cast.numbers.map(Number)
    if (nums.length !== 3 || !nums.every(isUint)) fail('numbers', '报数必须是三个非负整数')
    put(F.NUMBERS, uvarintBytes(nums))
  } else if (spec.required.indexOf(F.NUMBERS) >= 0) fail('numbers', '缺少报数')

  if (cast.longitude != null && cast.longitude !== '') {
    if (spec.allowed.indexOf(F.LONGITUDE) < 0) fail('field', '这种方法不用经度')
    const lon = Math.round(Number(cast.longitude) * 100)
    if (!Number.isInteger(lon) || Math.abs(lon) > MAX_LONGITUDE) fail('range', '经度无效')
    put(F.LONGITUDE, uvarintBytes([zigzag(lon)]))
  }

  const ov = cast.overrides || {}
  const mg = ov.monthGeneral ? ZHI.indexOf(ov.monthGeneral) + 1 : 0
  const hb = ov.hourBranch ? ZHI.indexOf(ov.hourBranch) + 1 : 0
  const nm = ov.nobleMode === 'day' ? 1 : ov.nobleMode === 'night' ? 2 : 0
  if ((ov.monthGeneral && mg === 0) || (ov.hourBranch && hb === 0) || (ov.nobleMode && nm === 0)) fail('overrides', '手动改动无效')
  if (mg || hb || nm) {
    if (spec.allowed.indexOf(F.LIUREN_OVERRIDES) < 0) fail('field', '这种方法没有手动改动')
    put(F.LIUREN_OVERRIDES, uvarintBytes([mg, hb, nm]))
  }

  if (!identityOnly) {
    const q = cleanText(cast.question, MAX_QUESTION, '备注')
    if (q) put(F.QUESTION, utf8Encode(q))

    const tags = []
    ;(cast.tags || []).forEach((t) => {
      const c = cleanText(t, MAX_CUSTOM_TAG, '标签')
      const s = TAG_ALIASES[c] || c
      if (s && tags.indexOf(s) < 0) tags.push(s)
    })
    if (tags.length > MAX_TAGS) fail('too-many', `标签最多 ${MAX_TAGS} 个`)
    let mask = 0
    const custom = []
    tags.forEach((t) => { const bit = TAG_BITS.indexOf(t); if (bit >= 0) mask += 2 ** bit; else custom.push(utf8Encode(t)) })
    if (mask) put(F.TAGS, uvarintBytes([mask]))
    custom.sort(compareBytes).forEach((b) => put(F.CUSTOM_TAG, b))

    if (cast.accuracy) {
      const a = ACCURACY.indexOf(ACCURACY_ALIASES[cast.accuracy] || cast.accuracy) + 1
      if (!a) fail('accuracy', '反馈只能是符合、部分、不符')
      put(F.ACCURACY, uvarintBytes([a]))
    }
  }
  return fields
}

function fieldsToBytes(fields) {
  const out = []
  fields.forEach((f) => { writeUvarint(out, f.num); writeUvarint(out, f.bytes.length); f.bytes.forEach((b) => out.push(b)) })
  return out
}

// 字节流 → 字段表；检查排序、重复、截断
function bytesToFields(bytes) {
  const fields = []
  let pos = 0
  while (pos < bytes.length) {
    const n = readUvarint(bytes, pos)
    const len = readUvarint(bytes, n.next)
    if (len.next + len.value > bytes.length) fail('truncated', '数据不完整')
    const value = bytes.slice(len.next, len.next + len.value)
    const prev = fields[fields.length - 1]
    if (prev) {
      if (n.value < prev.num) fail('noncanonical', '字段顺序不对')
      if (n.value === prev.num && (n.value !== F.CUSTOM_TAG || compareBytes(prev.bytes, value) >= 0)) fail('noncanonical', '字段重复')
    }
    fields.push({ num: n.value, bytes: value })
    pos = len.next + len.value
  }
  return fields
}

// 字段表 → cast；逐条核对规范形式
function fieldsToCast(fields) {
  if (!fields.length || fields[0].num !== F.METHOD) fail('method', '缺少方法')
  const one = (f) => { const v = readUvarints(f.bytes); if (v.length !== 1) fail('noncanonical', '字段长度不对'); return v[0] }
  const methodId = one(fields[0])
  const spec = METHODS[methodId]
  if (!spec) fail('unsupported', '这个 PBC 来自更新的版本，请更新到最新版本', { field: 0 })
  const cast = { method: spec.name }
  const seen = new Set()
  let lossy = false // 含有不认识的附注信息：重新编码时会丢掉
  const tags = []

  fields.slice(1).forEach((f) => {
    const num = f.num
    if (num < 64 || num >= 128) {
      if (KNOWN_IDENTITY.indexOf(num) < 0) fail('unsupported', '这个 PBC 来自更新的版本，请更新到最新版本', { field: num })
      if (spec.allowed.indexOf(num) < 0) fail('field', '这种方法不该有这个字段', { field: num })
    }
    seen.add(num)
    switch (num) {
      case F.TIME: cast.time = wallParts(unzigzag(one(f))); break
      case F.OFFSET: {
        const v = unzigzag(one(f))
        if (v === DEFAULT_OFFSET) fail('noncanonical', '写出了默认的时区偏移')
        if (Math.abs(v) > MAX_OFFSET) fail('range', '时区偏移无效')
        cast.offset = v
        break
      }
      case F.NUMBERS: {
        const v = readUvarints(f.bytes)
        if (v.length !== 3) fail('numbers', '报数必须是三个数')
        cast.numbers = v
        break
      }
      case F.LONGITUDE: {
        const v = unzigzag(one(f))
        if (Math.abs(v) > MAX_LONGITUDE) fail('range', '经度无效')
        cast.longitude = v / 100
        break
      }
      case F.LIUREN_OVERRIDES: {
        const v = readUvarints(f.bytes)
        if (v.length !== 3 || v[0] > 12 || v[1] > 12 || v[2] > 2) fail('overrides', '手动改动无效')
        if (!v[0] && !v[1] && !v[2]) fail('noncanonical', '写出了全为自动的手动改动')
        cast.overrides = {
          monthGeneral: v[0] ? ZHI[v[0] - 1] : null,
          hourBranch: v[1] ? ZHI[v[1] - 1] : null,
          nobleMode: v[2] === 1 ? 'day' : v[2] === 2 ? 'night' : null,
        }
        break
      }
      case F.QUESTION: cast.question = checkStoredText(f.bytes, MAX_QUESTION, '备注'); break
      case F.TAGS: {
        const mask = one(f)
        if (!mask) fail('noncanonical', '写出了空的标签')
        // 不认识的标签位来自更新的版本：附注信息，跳过
        TAG_BITS.forEach((t, i) => { if (Math.floor(mask / 2 ** i) % 2) tags.push(t) })
        if (mask >= 2 ** TAG_BITS.length) lossy = true
        break
      }
      case F.CUSTOM_TAG: {
        const t = checkStoredText(f.bytes, MAX_CUSTOM_TAG, '标签')
        if (TAG_BITS.indexOf(t) >= 0) fail('noncanonical', '自带标签应写在位图里')
        tags.push(t)
        break
      }
      case F.ACCURACY: {
        const a = one(f)
        if (a < 1 || a > 3) fail('accuracy', '反馈无效')
        cast.accuracy = ACCURACY[a - 1]
        break
      }
      default: lossy = true // 不认识的附注字段：跳过，重新编码时也不写回
    }
  })
  spec.required.forEach((num) => { if (!seen.has(num)) fail('field', '缺少必填字段', { field: num }) })
  if (tags.length) {
    // 位图里的标签按位序，自定义的接在后面
    const builtin = TAG_BITS.filter((t) => tags.indexOf(t) >= 0)
    cast.tags = builtin.concat(tags.filter((t) => TAG_BITS.indexOf(t) < 0))
    if (cast.tags.length > MAX_TAGS) fail('too-many', `标签最多 ${MAX_TAGS} 个`)
  }
  return { cast, lossy }
}

// ---------- 文字层：Crockford Base32 + bech32m 校验 ----------
function polymod(values) {
  const GEN = [0x3b6a57b2, 0x26508e6d, 0x1ea119fa, 0x3d4233dd, 0x2a1462b3]
  let chk = 1
  values.forEach((v) => {
    const top = chk >>> 25
    chk = (((chk & 0x1ffffff) << 5) ^ v) >>> 0
    for (let i = 0; i < 5; i++) if ((top >>> i) & 1) chk = (chk ^ GEN[i]) >>> 0
  })
  return chk
}
function hrpExpand(hrp) {
  const out = []
  for (let i = 0; i < hrp.length; i++) out.push(hrp.charCodeAt(i) >> 5)
  out.push(0)
  for (let i = 0; i < hrp.length; i++) out.push(hrp.charCodeAt(i) & 31)
  return out
}
function checksum(symbols) {
  const mod = polymod(hrpExpand(HRP).concat(symbols, [0, 0, 0, 0, 0, 0])) ^ BECH32M_CONST
  const out = []
  for (let i = 0; i < CHECK_LEN; i++) out.push((mod >>> (5 * (5 - i))) & 31)
  return out
}
function verify(symbols) { return polymod(hrpExpand(HRP).concat(symbols)) === BECH32M_CONST }

function bytesTo5(bytes) {
  const out = []
  let acc = 0
  let bits = 0
  bytes.forEach((b) => {
    acc = ((acc << 8) | b) & 0xfff
    bits += 8
    while (bits >= 5) { bits -= 5; out.push((acc >> bits) & 31) }
  })
  if (bits) out.push((acc << (5 - bits)) & 31)
  return out
}
function fiveToBytes(symbols) {
  const out = []
  let acc = 0
  let bits = 0
  symbols.forEach((v) => {
    acc = ((acc << 5) | v) & 0xfff
    bits += 5
    if (bits >= 8) { bits -= 8; out.push((acc >> bits) & 0xff) }
  })
  if (bits >= 5 || ((acc << (8 - bits)) & 0xff)) fail('noncanonical', 'PBC 末尾的补齐位不对')
  return out
}

function bytesToText(bytes) {
  const symbols = [VERSION].concat(bytesTo5(bytes))
  return PREFIX + symbols.concat(checksum(symbols)).map((v) => ALPHABET[v]).join('')
}

// §5.3 输入预处理：只在这里容错
function normalizeInput(text) {
  let s = String(text == null ? '' : text)
  if (typeof s.normalize === 'function') s = s.normalize('NFKC')
  s = s.toUpperCase().replace(/[\s\-‐-―−﹘﹣－​-‍⁠﻿]/g, '')
  return s.replace(/O/g, '0').replace(/[IL]/g, '1')
}

// 校验失败时找“只错一个字符就能对上”的位置，只提示，不纠正
function locateTypo(symbols) {
  const hits = []
  for (let i = 0; i < symbols.length && hits.length < 2; i++) {
    const orig = symbols[i]
    for (let v = 0; v < 32; v++) {
      if (v === orig) continue
      symbols[i] = v
      if (verify(symbols)) { hits.push(i); break }
    }
    symbols[i] = orig
  }
  return hits.length === 1 ? hits[0] : -1
}

function textToBytes(text) {
  const s = normalizeInput(text)
  if (s.slice(0, PREFIX.length) !== PREFIX) fail('prefix', '不是 PBC')
  const body = s.slice(PREFIX.length)
  if (body.length < 1 + CHECK_LEN + 1) fail('length', 'PBC 太短')
  const symbols = []
  for (let i = 0; i < body.length; i++) {
    const v = ALPHABET.indexOf(body[i])
    if (v < 0) fail('char', `第 ${PREFIX.length + i + 1} 个字符不是 PBC里会有的字符`, { position: PREFIX.length + i })
    symbols.push(v)
  }
  if (!verify(symbols)) {
    const at = locateTypo(symbols.slice())
    fail('checksum', at >= 0 ? `PBC 校验不通过，可能是第 ${PREFIX.length + at + 1} 个字符（不算连字符）抄错了` : 'PBC 校验不通过，可能抄错了', { position: at >= 0 ? PREFIX.length + at : -1 })
  }
  if (symbols[0] !== VERSION) fail('version', '这个 PBC 来自更新的版本，请更新到最新版本')
  return fiveToBytes(symbols.slice(1, symbols.length - CHECK_LEN))
}

// ---------- 对外接口 ----------
// cast → 规范形式的卦码（不带分隔符）。identity: true 时只编卦本身
function encode(cast, options) {
  const identityOnly = Boolean(options && options.identity)
  return bytesToText(fieldsToBytes(castToFields(cast, identityOnly)))
}

// 卦码 → { cast, code, identity }。不规范、不认识的一律抛 CastCodeError
function decode(text) {
  const bytes = textToBytes(text)
  const fields = bytesToFields(bytes)
  const { cast, lossy } = fieldsToCast(fields)
  const code = encode(cast)
  // 带着不认识的附注信息时，code 会比原文短（附注被丢掉），这是规范要求；
  // 除此之外原文必须本来就是规范形式（逐条检查之外再兜一次底）
  if (!lossy && normalizeInput(text) !== code) fail('noncanonical', 'PBC 不是规范写法')
  return { cast, code, identity: encode(cast, { identity: true }) }
}

// 只取身份码：判断是不是同一卦用它
function identityOf(text) { return decode(text).identity }

// 卦例集（规范 §13）：每行一条卦码；空行、第一个非空白字符是 # 的说明行跳过；行内不能带说明。
// 返回每条卦码一项：{ line（从 1 起的行号）, text（原文）, cast, code, identity }，解不开的是 { line, text, error }。
// 解不开的行不影响其他行；怎么处理（跳过、报错）由调用方决定。
function readCollection(text) {
  const out = []
  String(text == null ? '' : text).replace(/^﻿/, '').split(/\r\n|\r|\n/).forEach((raw, i) => {
    const s = raw.trim()
    if (!s || s.charAt(0) === '#' || s.charAt(0) === '＃') return
    try { out.push(Object.assign({ line: i + 1, text: s }, decode(s))) } catch (err) {
      out.push({ line: i + 1, text: s, error: err })
    }
  })
  return out
}

// 显示用：每 5 个字符一个连字符
function format(code, group) {
  const n = group || 5
  const s = String(code)
  const parts = []
  for (let i = 0; i < s.length; i += n) parts.push(s.slice(i, i + n))
  return parts.join('-')
}

// 小程序码的 scene（≤32 个字符）：身份字节流的 base64url，不带前缀和校验
const B64 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_'
function toScene(cast) {
  const bytes = fieldsToBytes(castToFields(cast, true))
  let out = ''
  for (let i = 0; i < bytes.length; i += 3) {
    const n = (bytes[i] << 16) | ((bytes[i + 1] || 0) << 8) | (bytes[i + 2] || 0)
    const chars = Math.min(4, Math.ceil(((bytes.length - i) * 8) / 6))
    for (let k = 0; k < chars; k++) out += B64[(n >> (18 - 6 * k)) & 63]
  }
  return out
}
function fromScene(scene) {
  const s = String(scene || '')
  if (s.length % 4 === 1) fail('length', '小程序码参数无效')
  const bytes = []
  for (let i = 0; i < s.length; i += 4) {
    const chunk = s.slice(i, i + 4)
    let n = 0
    for (let k = 0; k < 4; k++) {
      const v = k < chunk.length ? B64.indexOf(chunk[k]) : 0
      if (v < 0) fail('char', '小程序码参数无效')
      n = (n << 6) | v
    }
    const count = chunk.length - 1
    for (let k = 0; k < count; k++) bytes.push((n >> (16 - 8 * k)) & 0xff)
  }
  const fields = bytesToFields(bytes)
  if (fields.some((f) => f.num >= 64)) fail('noncanonical', '小程序码参数里不能有附注')
  const { cast } = fieldsToCast(fields)
  // 补齐位不为 0 等写法，重新编码后对不上，一并拒收
  if (toScene(cast) !== s) fail('noncanonical', '小程序码参数不是规范写法')
  return cast
}

// ---------- 和往昔记录互转 ----------
const pad = (n) => String(n).padStart(2, '0')
function parseDateTime(dateStr, timeStr) {
  const d = String(dateStr || '').match(/^(-?\d{1,6})-(\d{1,2})-(\d{1,2})$/)
  const t = String(timeStr || '').match(/^(\d{1,2}):(\d{1,2})(?::(\d{1,2}))?$/)
  if (!d || !t) fail('time', '开始时间无效')
  return { y: Number(d[1]), mo: Number(d[2]), d: Number(d[3]), h: Number(t[1]), mi: Number(t[2]), s: Number(t[3] || 0) }
}
function dateStrOf(t) { return `${t.y}-${pad(t.mo)}-${pad(t.d)}` }
function timeStrOf(t) { return `${pad(t.h)}:${pad(t.mi)}${t.s ? `:${pad(t.s)}` : ''}` }

// 往昔记录（serializeHistoryItem 的格式）→ cast
function fromRecord(record) {
  if (!record) fail('input', '缺少记录')
  const annotations = { tags: record.tags || [], accuracy: record.accuracy || null }
  if (record.type === 'xiaoliuren') {
    const input = record.xlrInput || {}
    return Object.assign({ method: 'xiaoliuren', time: parseDateTime(input.dateStr, input.timeStr), numbers: input.nums || null, question: input.question || '' }, annotations)
  }
  if (record.type === 'liuren') {
    const input = record.liurenInput || {}
    return Object.assign({
      method: 'liuren',
      time: parseDateTime(input.dateStr, input.timeStr),
      longitude: input.longitude == null || input.longitude === '' ? null : input.longitude,
      overrides: input.overrides || null,
      question: input.question || '',
    }, annotations)
  }
  const m = String(record.timestamp || '').match(/^(\d{1,6})-(\d{1,2})-(\d{1,2}) (\d{1,2}:\d{1,2}(?::\d{1,2})?)$/)
  if (!m) fail('time', '开始时间无效')
  return Object.assign({ method: 'meihua', time: parseDateTime(`${m[1]}-${m[2]}-${m[3]}`, m[4]), numbers: record.inputNums, question: record.note || '' }, annotations)
}

// cast → 各方法的排盘输入。梅花给出钟面时刻的毫秒数，直接交给 performDivination(nums, wallMs)
function toInput(cast) {
  const t = cast.time
  const base = { question: cast.question || '', tags: cast.tags || [], accuracy: cast.accuracy || null, offset: cast.offset == null ? DEFAULT_OFFSET : cast.offset }
  if (cast.method === 'meihua') {
    return Object.assign(base, { method: 'meihua', nums: cast.numbers.slice(), wallMs: wallSeconds(t) * 1000, timestamp: `${dateStrOf(t)} ${pad(t.h)}:${pad(t.mi)}:${pad(t.s)}` })
  }
  if (cast.method === 'xiaoliuren') {
    return Object.assign(base, { method: 'xiaoliuren', dateStr: dateStrOf(t), timeStr: timeStrOf(t), nums: cast.numbers ? cast.numbers.slice() : null })
  }
  return Object.assign(base, {
    method: 'liuren',
    dateStr: dateStrOf(t),
    timeStr: timeStrOf(t),
    longitude: cast.longitude == null ? null : cast.longitude,
    overrides: cast.overrides || { monthGeneral: null, hourBranch: null, nobleMode: null },
  })
}

module.exports = {
  CastCodeError,
  encode,
  decode,
  identityOf,
  readCollection,
  format,
  normalizeInput,
  toScene,
  fromScene,
  fromRecord,
  toInput,
  MAX_QUESTION,
  TAG_BITS,
  // 测试用：直接拼字节、拼文字，造不规范的样例
  _internal: { polymod, hrpExpand, BECH32M_CONST, fieldsToBytes, bytesToFields, bytesToText, textToBytes, castToFields, utf8Encode, utf8Decode, wallSeconds, wallParts },
}
