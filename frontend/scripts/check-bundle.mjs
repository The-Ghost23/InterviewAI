import {readFileSync, statSync} from 'node:fs'
import {fileURLToPath} from 'node:url'
import {gzipSync} from 'node:zlib'
import assert from 'node:assert/strict'
const dist = fileURLToPath(new URL('../dist/', import.meta.url))
const manifest = JSON.parse(readFileSync(`${dist}.vite/manifest.json`, 'utf8'))
const entry = Object.values(manifest).find(chunk => chunk.isEntry)
assert(entry, 'Missing production entry')
const initial = new Set()
function visit(chunk) {
  if (initial.has(chunk.file)) return
  initial.add(chunk.file)
  for (const dependency of chunk.imports || []) visit(manifest[dependency])
}
visit(entry)
let bytes = 0, gzip = 0
for (const file of initial) {
  const data = readFileSync(dist + file)
  bytes += data.length
  gzip += gzipSync(data).length
}
assert(bytes < 500_000, `Initial JavaScript exceeds 500 KB: ${bytes}`)
assert(gzip < 150_000, `Initial gzip JavaScript exceeds 150 KB: ${gzip}`)
for (const name of ['App', 'History', 'Progress', 'InterviewRoom']) {
  const chunk = manifest[`src/${name}.tsx`]
  assert(chunk?.isDynamicEntry, `${name} must stay lazy-loaded`)
  assert(!initial.has(chunk.file), `${name} must not be in the initial import graph`)
}
for (const chunk of Object.values(manifest)) {
  if (chunk.file.endsWith('.js')) assert(statSync(dist + chunk.file).size < 500_000, `${chunk.file} exceeds 500 KB`)
}
console.log(`Bundle budget passed: ${(bytes/1000).toFixed(1)} KB initial JS, ${(gzip/1000).toFixed(1)} KB gzip. Workspace and routes load on demand.`)
