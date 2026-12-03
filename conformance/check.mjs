#!/usr/bin/env node
// Checks an implementation's results against the golden cases, and reports the conformance level it reaches for
// reading (decode) and writing (encode). No dependencies: Node 18 or later.
//
//   node conformance/check.mjs <results.jsonl> [--claims <implementation.json>] [--failures <n>]
//
// Results are JSON lines, one per codec made or refused and one per case run (schema/result.schema.json):
//   {"codec":"fr","made":"made"}
//   {"text":"1,5 km","codec":"fr","got":{"dimension":"m","value":"1500"}}
//   {"quantity":"1500 m","codec":"fr","got":"1 500 m"}
//   {"family":"decode plain: 1e{n} m","n":1000000,"time":24.2}
//   {"operation":"1 km + 500 m","got":{"dimension":"m","value":"1500"}}
// A level is reached when every case its features cover passes, the codecs' own making or refusing included.
// Operation cases are a level of their own, 1 when every one passes.
// Complexity families are checked apart: each measured time, in reference operations, within its bound.
// With --claims, exits 1 when a claimed level is not reached.
import { existsSync, readdirSync, readFileSync } from "node:fs"
import { dirname, join } from "node:path"
import { fileURLToPath } from "node:url"

const root = join(dirname(fileURLToPath(import.meta.url)), "..")
const json = (path) => JSON.parse(readFileSync(path, "utf8"))
const jsonLines = (path) =>
  readFileSync(path, "utf8").split("\n").filter((l) => l.trim() !== "").map((l, i) => {
    try {
      return JSON.parse(l)
    } catch {
      throw new Error(`${path}:${i + 1}: not JSON`)
    }
  })
const args = process.argv.slice(2)
const flag = (name) => {
  const i = args.indexOf(name)
  return i === -1 ? undefined : args[i + 1]
}
if (args.length === 0 || args[0].startsWith("--")) {
  console.error("usage: node conformance/check.mjs <results.jsonl> [--claims <implementation.json>] [--failures <n>]")
  process.exit(2)
}
// What the implementation did, by codec and input
const made = {}
const got = { decode: new Map(), encode: new Map(), vocabulary: new Map(), operations: new Map() }
// A vocabulary case's input, one text however its results file spells it
const inputKey = (r) => JSON.stringify("vocabulary" in r ? ["vocabulary", r.vocabulary] : ["merge", r.merge])
const timed = new Map()
for (const r of jsonLines(args[0])) {
  if ("operation" in r) got.operations.set(r.operation, r.got)
  else if ("family" in r) timed.set(`${r.family}\u0000${r.n}`, r)
  else if ("made" in r) made[r.codec] = r.made
  else if ("vocabulary" in r || "merge" in r) got.vocabulary.set(inputKey(r), r.got)
  else if ("text" in r) got.decode.set(`${r.codec}\u0000${r.text}`, r.got)
  else if ("quantity" in r) got.encode.set(`${r.codec}\u0000${r.quantity}`, r.got)
}
const claimsPath = flag("--claims")
const shown = Number(flag("--failures") ?? 10)

const codecs = json(join(root, "codecs.json"))
const levels = json(join(root, "conformance", "levels.json"))
const same = (a, b) => JSON.stringify(a ?? null) === JSON.stringify(b ?? null)
const value = (x) => x === null || x === undefined ? null : { dimension: x.dimension, value: x.value }

// Every case, with the features it needs and whether the results pass it
const cases = { decode: [], encode: [] }
for (const [name, codec] of Object.entries(codecs)) {
  const expected = codec.valid === false ? "refused" : "made"
  // Making or refusing the codec is a case of both directions
  for (const direction of ["decode", "encode"]) {
    cases[direction].push({
      id: `codec ${name}`,
      features: codec.features,
      pass: made[name] === expected,
      got: made[name] ?? "missing",
      want: expected
    })
  }
}
for (const direction of ["decode", "encode"]) {
  const dir = join(root, "cases", direction)
  const key = direction === "decode" ? "text" : "quantity"
  for (const file of readdirSync(dir).filter((f) => f.endsWith(".jsonl")).sort()) {
    for (const c of jsonLines(join(dir, file))) {
      const id = `${c.codec}\u0000${c[key]}`
      const present = got[direction].has(id)
      const g = present ? got[direction].get(id) : "missing"
      const pass = present && (direction === "decode" ? same(value(g), c.expect) : same(g, c.expect))
      cases[direction].push({
        id: `${direction} ${c.codec} ${JSON.stringify(c[key])}`,
        features: c.features,
        pass,
        got: g,
        want: c.expect
      })
    }
  }
}

// Vocabulary cases: making or refusing a vocabulary, or merging a pair, counts in both directions
const vocabularyPath = join(root, "cases", "vocabulary.jsonl")
if (existsSync(vocabularyPath)) {
  for (const c of jsonLines(vocabularyPath)) {
    const key = inputKey(c)
    const present = got.vocabulary.has(key)
    const g = present ? got.vocabulary.get(key) : "missing"
    for (const direction of ["decode", "encode"]) {
      cases[direction].push({ id: `vocabulary ${c.about}`, features: c.features, pass: g === c.expect, got: g, want: c.expect })
    }
  }
}

const within = (features, level) => features.every((f) => level.features.includes(f))
const report = {}
let failed = false
for (const direction of ["decode", "encode"]) {
  const all = cases[direction]
  let reached = 0
  for (const level of [...levels].sort((a, b) => a.level - b.level)) {
    if (all.filter((c) => within(c.features, level)).every((c) => c.pass)) reached = level.level
    else break
  }
  const passed = all.filter((c) => c.pass).length
  report[direction] = reached
  const name = levels.find((l) => l.level === reached)?.name ?? "none"
  console.log(`${direction}: level ${reached} (${name}), ${passed}/${all.length} cases pass`)
  // The failures keeping the next level out of reach first
  const next = levels.find((l) => l.level === reached + 1)
  const blocking = all.filter((c) => !c.pass && (next === undefined || within(c.features, next)))
  for (const c of blocking.slice(0, shown)) {
    console.log(`  ${c.id}: got ${JSON.stringify(c.got)}, want ${JSON.stringify(c.want)}  [${c.features.join(", ")}]`)
  }
  if (blocking.length > shown) console.log(`  … ${blocking.length - shown} more`)
}
// Operations: each case's outcome, exactly
const operationsPath = join(root, "cases", "operations.jsonl")
if (existsSync(operationsPath)) {
  const all = jsonLines(operationsPath).map((c) => {
    const present = got.operations.has(c.about)
    const g = present ? got.operations.get(c.about) : "missing"
    return { id: `operation ${c.about}`, pass: present && same(g, c.expect), got: g, want: c.expect }
  })
  const passed = all.filter((c) => c.pass).length
  report.operations = passed === all.length ? 1 : 0
  console.log(`operations: level ${report.operations}, ${passed}/${all.length} cases pass`)
  const failing = all.filter((c) => !c.pass)
  for (const c of failing.slice(0, shown)) console.log(`  ${c.id}: got ${JSON.stringify(c.got)}, want ${JSON.stringify(c.want)}`)
  if (failing.length > shown) console.log(`  … ${failing.length - shown} more`)
}
// Complexity: a time t(L), in reference operations (the same implementation's cold time for the reference input), is
// within C × f(L / L0): f(x) = x^degree × max(1, log2 x)^log, L0 the reference's length, L the input's length (decode)
// or the text written's (encode, the input's when refused). Lengths count code points.
const length = (s) => [...s].length
const inputOf = (i, n) =>
  i.template !== undefined ? i.template.replaceAll("{n}", String(n)) : i.prefix + i.repeat.repeat(n) + i.suffix
const complexityPath = join(root, "cases", "complexity.jsonl")
let measured = 0
const over = []
for (const f of jsonLines(complexityPath)) {
  const l0 = length(f.reference.text ?? f.reference.quantity)
  for (const n of f.sizes) {
    const r = timed.get(`${f.family}\u0000${n}`)
    if (r === undefined) continue
    measured++
    const input = inputOf(f.input, n)
    const l = f.size === "output" && typeof r.got === "string" ? length(r.got) : length(input)
    const x = Math.max(1, l / l0)
    const budget = f.bound.constant * x ** f.bound.degree * Math.max(1, Math.log2(x)) ** f.bound.log
    if (!(r.time <= budget)) over.push(`${f.family} n=${n} (L=${l}): ${r.time} reference operations, bound ${budget.toFixed(0)}`)
  }
}
if (timed.size > 0) {
  const families = jsonLines(complexityPath).reduce((k, f) => k + f.sizes.length, 0)
  console.log(`complexity: ${measured - over.length}/${families} measurements within their bounds`)
  for (const o of over.slice(0, shown)) console.log(`  ${o}`)
  if (over.length > 0) failed = true
}
if (claimsPath !== undefined) {
  const claims = json(claimsPath).levels ?? {}
  for (const direction of ["decode", "encode", "operations"]) {
    const claimed = claims[direction] ?? 0
    if (claimed > report[direction]) {
      console.log(`claim not met: ${direction} level ${claimed}, reached ${report[direction]}`)
      failed = true
    }
  }
}
process.exit(failed ? 1 : 0)
