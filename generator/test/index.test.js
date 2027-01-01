const { test, beforeEach } = require('node:test')
const assert = require('node:assert')
const Module = require('node:module')
const path = require('node:path')

// stand-ins for what the handler requires, so nothing touches AWS or the disk
let sent, written, generated, globbed
class Command {
  constructor(input) { this.input = input }
}
class GetObjectCommand extends Command {}
class PutObjectCommand extends Command {}
const fakes = {
  '@aws-sdk/client-s3': {
    S3Client: class {
      async send(command) {
        sent.push(command)
        return { Body: '{"masjids": {}}' }
      }
    },
    GetObjectCommand,
    PutObjectCommand,
  },
  'node:fs/promises': {
    writeFile: async (file, body) => { written.push([file, body]) },
    readFile: async () => '{"masjids": {}}',
  },
  fs: { createReadStream: (file) => `stream of ${file}` },
  glob: { glob: async () => globbed },
  './generate': async (...args) => { generated.push(args) },
}
const originalLoad = Module._load
Module._load = function (request, parent, ...rest) {
  const fromHandler = parent?.filename === path.join(__dirname, '..', 'index.js')
  return fromHandler && request in fakes ? fakes[request] : originalLoad.call(this, request, parent, ...rest)
}

const { handler } = require('../index')

beforeEach(() => {
  sent = []
  written = []
  generated = []
  globbed = ['index.html', 'masjids', 'a.css', 'a.js', 'a.json', 'a.png', 'a.svg', 'a.ico', 'a.webmanifest', 'a.woff']
    .map((file) => `/tmp/dist/${file}`)
  process.env.S3_BUCKET = 'bucket'
})

test('builds the site from the data file and uploads it', async () => {
  assert.strictEqual(await handler({}, { functionName: 'test' }), true)

  assert.ok(sent[0] instanceof GetObjectCommand)
  assert.deepStrictEqual(sent[0].input, { Bucket: 'bucket', Key: 'data/notified.json' })
  assert.deepStrictEqual(written, [['/tmp/notified.json', '{"masjids": {}}']])
  assert.deepStrictEqual(generated, [['/tmp/notified.json', '/tmp/dist']])

  const uploads = Object.fromEntries(sent.slice(1).map(({ input }) => [input.Key, input.ContentType]))
  assert.deepStrictEqual(uploads, {
    'static/index.html': 'text/html; charset=utf-8',
    'static/masjids': 'text/html; charset=utf-8',
    'static/a.css': 'text/css; charset=utf-8',
    'static/a.js': 'application/javascript; charset=utf-8',
    'static/a.json': 'application/json; charset=utf-8',
    'static/a.png': 'image/png',
    'static/a.svg': 'image/svg+xml',
    'static/a.ico': 'image/x-icon',
    'static/a.webmanifest': 'application/manifest+json',
    'static/a.woff': 'application/octet-stream',
    'static/data.json': 'application/json; charset=utf-8',
  })
})

test('refuses to run without a bucket', async () => {
  delete process.env.S3_BUCKET
  await assert.rejects(handler({}, { functionName: 'test' }), /No S3 bucket set/)
  assert.deepStrictEqual(sent, [])
})
