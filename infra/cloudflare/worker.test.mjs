import { test } from 'node:test';
import assert from 'node:assert/strict';
import worker from './worker.mjs';

const data = new TextEncoder().encode('0123456789');
function environment() {
  return {
    ATLAS_ARCHIVES: {
      async head(key) { return key === 'institutions.pmtiles' ? { size: 10, httpEtag: '"v1"' } : null; },
      async get(key, options) {
        const { offset = 0, length = 10 } = options.range || {};
        return { body: data.slice(offset, offset + length) };
      },
    },
    MARTIN_ORIGIN: 'https://martin.example.test', DATASET_VERSION: 'test-v1',
  };
}
const archive = 'https://atlas.example.test/archives/institutions.pmtiles';
for (const [range, expected, contentRange] of [
  ['bytes=0-0', '0', 'bytes 0-0/10'],
  ['bytes=3-', '3456789', 'bytes 3-9/10'],
  ['bytes=-4', '6789', 'bytes 6-9/10'],
  ['bytes=7-999', '789', 'bytes 7-9/10'],
]) {
  test(`R2 supports ${range}`, async () => {
    const response = await worker.fetch(new Request(archive, { headers: { Range: range } }), environment(), {});
    assert.equal(response.status, 206);
    assert.equal(response.headers.get('Content-Range'), contentRange);
    assert.equal(Number(response.headers.get('Content-Length')), expected.length);
    assert.equal(await response.text(), expected);
  });
}
for (const range of ['bytes=10-', 'bytes=8-2', 'bytes=-0', 'bytes=-', 'bytes=0-1,3-4']) {
  test(`R2 rejects ${range}`, async () => {
    const response = await worker.fetch(new Request(archive, { headers: { Range: range } }), environment(), {});
    assert.equal(response.status, 416);
    assert.equal(response.headers.get('Content-Range'), 'bytes */10');
  });
}
test('HEAD has no body and full archive length', async () => {
  const response = await worker.fetch(new Request(archive, { method: 'HEAD' }), environment(), {});
  assert.equal(response.status, 200); assert.equal(response.headers.get('Content-Length'), '10');
  assert.equal(await response.text(), '');
});
test('If-Range mismatch returns entire archive', async () => {
  const response = await worker.fetch(new Request(archive, { headers: { Range: 'bytes=0-0', 'If-Range': '"old"' } }), environment(), {});
  assert.equal(response.status, 200); assert.equal(await response.text(), '0123456789');
});
test('If-None-Match returns 304', async () => {
  const response = await worker.fetch(new Request(archive, { headers: { 'If-None-Match': '"v1"' } }), environment(), {});
  assert.equal(response.status, 304);
});
test('canonical topic order shares a cache; different topic selections do not', async () => {
  const originalFetch = globalThis.fetch, originalCaches = globalThis.caches;
  const entries = new Map(); let requests = 0;
  globalThis.caches = { default: {
    async match(request) { return entries.get(request.url)?.clone(); },
    async put(request, response) { entries.set(request.url, response.clone()); },
  } };
  globalThis.fetch = async url => { requests++; return new Response(new URL(url).search, { headers: { 'Content-Type': 'application/x-protobuf' } }); };
  const tasks = []; const ctx = { waitUntil(task) { tasks.push(task); } };
  try {
    const first = await worker.fetch(new Request('https://atlas.example.test/tiles/atlas/1/0/0?topics=mpc,psi'), environment(), ctx);
    assert.equal(first.status, 200); await Promise.all(tasks);
    const second = await worker.fetch(new Request('https://atlas.example.test/tiles/atlas/1/0/0?topics=psi,mpc'), environment(), ctx);
    assert.equal(await first.text(), await second.text()); assert.equal(requests, 1);
    await worker.fetch(new Request('https://atlas.example.test/tiles/atlas/1/0/0?topics=dp'), environment(), ctx);
    assert.equal(requests, 2); await Promise.all(tasks);
    await worker.fetch(new Request('https://atlas.example.test/tiles/atlas/1/0/0?topics=dp&q=Singapore'), environment(), ctx);
    assert.equal(requests, 3);
  } finally { globalThis.fetch = originalFetch; globalThis.caches = originalCaches; }
});
test('invalid tile coordinates or unknown filters rejected before origin fetch', async () => {
  for (const path of ['/tiles/atlas/1/3/0', '/tiles/atlas/15/0/0', '/tiles/atlas/1/0/0?topics=bogus', '/tiles/atlas/1/0/0?secret=yes']) {
    const response = await worker.fetch(new Request('https://atlas.example.test' + path), environment(), {});
    assert.equal(response.status, 400);
  }
});
