// Types for @wjsgzz/pbcode — the PBC (PB1) reference implementation. See SPEC.md.

export type Method = 'meihua' | 'xiaoliuren' | 'liuren'
export type Branch = '子' | '丑' | '寅' | '卯' | '辰' | '巳' | '午' | '未' | '申' | '酉' | '戌' | '亥'

/** Local wall-clock time as the user saw it. Proleptic Gregorian, astronomical years (year 0 exists). */
export interface WallTime { y: number; mo: number; d: number; h?: number; mi?: number; s?: number }

export interface Cast {
  method: Method
  time: WallTime
  /** Minutes east of UTC. Default 480 (UTC+8). */
  offset?: number
  /** Three non-negative integers, exactly as the user gave them. Required for meihua. */
  numbers?: [number, number, number] | null
  /** Degrees, east positive, stored to 0.01°. liuren only. */
  longitude?: number | null
  /** Manual overrides. liuren only. */
  overrides?: { monthGeneral?: Branch | null; hourBranch?: Branch | null; nobleMode?: 'day' | 'night' | null } | null
  /** Annotation: the question, at most 30 characters. */
  question?: string
  /** Annotation: at most 3 tags, each at most 8 characters. */
  tags?: string[]
  /** Annotation: feedback — 符合 (matched), 部分 (partly), 不符 (did not match). */
  accuracy?: '符合' | '部分' | '不符' | null
}

export class CastCodeError extends Error {
  /** e.g. 'checksum', 'noncanonical', 'unsupported', 'field', 'too-long', 'version' */
  code: string
  /** For 'checksum' and 'char': index of the suspected wrong character (0-based, separators removed), or -1. */
  position?: number
  /** For 'unsupported' and 'field': the field number involved. */
  field?: number
}

/** Encode a cast into its canonical code (uppercase, no separators). identity: true drops annotations. */
export function encode(cast: Cast, options?: { identity?: boolean }): string
/** Decode a code. Accepts display form, lowercase, full-width and O/I/L look-alikes; rejects anything non-canonical. */
export function decode(text: string): { cast: Cast; code: string; identity: string }
/** The identity code: compare these to tell whether two codes are the same cast. */
export function identityOf(text: string): string
/** Read a collection (SPEC §13): one code per line; blank lines and lines starting with # are skipped. */
export function readCollection(text: string): Array<
  | { line: number; text: string; cast: Cast; code: string; identity: string; error?: undefined }
  | { line: number; text: string; error: CastCodeError; cast?: undefined }
>
/** Display form: a hyphen every `group` characters (default 5). */
export function format(code: string, group?: number): string
/** The input clean-up of SPEC §8 (NFKC, uppercase, strip separators, O→0, I/L→1). */
export function normalizeInput(text: string): string
/** Compact form (SPEC §7.3): base64url of the identity bytes, for tight QR payloads. */
export function toScene(cast: Cast): string
export function fromScene(scene: string): Cast
export const MAX_QUESTION: number
export const TAG_BITS: readonly string[]
