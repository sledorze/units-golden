#!/usr/bin/env node
// Checks an implementation's results against the golden cases, and reports the conformance level it reaches for
// reading (decode) and writing (encode). No dependencies: Node 18 or later.
//
//   node conformance/check.mjs <results.json> [--claims <implementation.json>] [--failures <n>]
//
// A level is reached when every case its features cover passes: a case needs the features of its codec and of its
// file. With --claims, exits 1 when a claimed level is not reached.
import { readdirSync, readFileSync } from "node:fs"
import { dirname, join } from "node:path"
import { fileURLToPath } from "node:url"

const root = join(dirname(fileURLToPath(import.meta.url)), "..")
const json = (path) => JSON.parse(readFileSync(path, "utf8"))
const args = process.argv.slice(2)
const flag = (name) => {
  const i = args.indexOf(name)
  return i === -1 ? undefined : args[i + 1]
}
if (args.length === 0 || args[0].startsWith("--")) {
  console.error("usage: node conformance/check.mjs <results.json> [--claims <implementation.json>] [--failures <n>]")
  process.exit(2)
}
const results = json(args[0])
const claimsPath = flag("--claims")
const shown = Number(flag("--failures") ?? 10)

const codecs = json(join(root, "codecs.json"))
const levels = json(join(root, "conformance", "levels.json"))
const same = (a, b) => JSON.stringify(a ?? null) === JSON.stringify(b ?? null)
const value = (x) => x === null || x === undefined ? null : { dimension: x.dimension, value: x.value }

// Every case, with the features it needs and whether the results pass it
const cases = { decode: [], encode: [] }
for (const [name, codec] of Object.entries(codecs)) {
  const made = results.codecs?.[name]
  const expected = codec.valid === false ? "refused" : "made"
  // Making or refusing the codec is a case of both directions
  for (const direction of ["decode", "encode"]) {
    cases[direction].push({
      id: `codec ${name}`,
      features: codec.features,
      pass: made === expected,
      got: made ?? "missing",
      want: expected
    })
  }
}
for (const direction of ["decode", "encode"]) {
  const dir = join(root, "cases", direction)
  for (const file of readdirSync(dir).filter((f) => f.endsWith(".json")).sort()) {
    const data = json(join(dir, file))
    const key = direction === "decode" ? "text" : "quantity"
    for (const c of data.cases) {
      for (const [name, want] of Object.entries(c.expect)) {
        const features = [...new Set([...codecs[name].features, ...(data.features ?? [])])]
        const row = results[direction]?.[name]
        const present = row !== undefined && Object.hasOwn(row, c[key])
        const got = present ? row[c[key]] : "missing"
        const pass = present && (direction === "decode" ? same(value(got), want) : same(got, want))
        cases[direction].push({ id: `${direction} ${name} ${JSON.stringify(c[key])}`, features, pass, got, want })
      }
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
if (claimsPath !== undefined) {
  const claims = json(claimsPath).levels ?? {}
  for (const direction of ["decode", "encode"]) {
    const claimed = claims[direction] ?? 0
    if (claimed > report[direction]) {
      console.log(`claim not met: ${direction} level ${claimed}, reached ${report[direction]}`)
      failed = true
    }
  }
}
process.exit(failed ? 1 : 0)
