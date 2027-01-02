const { test } = require('node:test')
const assert = require('node:assert')
const Module = require('node:module')
const path = require('node:path')

let calls
const existing = new Set()
const record = (name) => (...args) => { calls.push([name, ...args]) }
const fakes = {
  fs: {
    existsSync: (dir) => existing.has(dir),
    rmSync: record('rm'),
    mkdirSync: record('mkdir'),
    cpSync: record('cp'),
    symlinkSync: record('symlink'),
  },
  child_process: { execFileSync: record('exec') },
}
const originalLoad = Module._load
Module._load = function (request, parent, ...rest) {
  const fromGenerate = parent?.filename === path.join(__dirname, '..', 'generate.js')
  return fromGenerate && request in fakes ? fakes[request] : originalLoad.call(this, request, parent, ...rest)
}

const generate = require('../generate')

const copiedTo = () => calls.filter(([name]) => name === 'cp').map(([, , destination]) => destination)

test('copies the sources, builds with vite in its own process and collects the site', async () => {
  calls = []
  await generate('/tmp/notified.json', '/tmp/dist')

  assert.ok(!calls.some(([name]) => name === 'rm'))
  assert.ok(copiedTo().includes('/tmp/generator/svelte/src/routes/notified.json'))

  // node_modules is linked, not copied
  assert.ok(!copiedTo().includes('/tmp/generator/node_modules'))
  assert.deepStrictEqual(
    calls.find(([name]) => name === 'symlink').slice(1),
    [path.join(__dirname, '..', 'node_modules'), '/tmp/generator/node_modules', 'dir'])

  const exec = calls.findIndex(([name]) => name === 'exec')
  const [, command, args, options] = calls[exec]
  assert.strictEqual(command, process.execPath)
  assert.deepStrictEqual(args, ['/tmp/generator/node_modules/vite/bin/vite.js', 'build'])
  assert.strictEqual(options.cwd, '/tmp/generator/svelte')
  assert.ok(exec > calls.findIndex(([, , destination]) => destination?.endsWith?.('notified.json')))

  for (const file of ['index.html', '_app', 'favicon.png', 'favicon.svg', 'apple-touch-icon.png', 'favicon.ico', 'icon-192.png', 'icon-512.png', 'icon-maskable-512.png', 'site.webmanifest', 'jumas', 'masjids']) {
    assert.ok(copiedTo().includes(`/tmp/dist/${file}`), file)
  }
})

test('starts from empty directories when the Lambda is reused', async () => {
  calls = []
  existing.add('/tmp/dist').add('/tmp/generator')
  await generate('/tmp/notified.json', '/tmp/dist')

  assert.deepStrictEqual(
    calls.filter(([name]) => name === 'rm').map(([, dir]) => dir),
    ['/tmp/dist', '/tmp/generator'])
})
