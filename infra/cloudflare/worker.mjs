/** Public atlas tiles only: R2 range requests + a query-aware Martin cache.
 * Bind ATLAS_ARCHIVES to R2; set MARTIN_ORIGIN to your HTTPS tile origin.
 * This worker intentionally does not proxy scholar/profile API endpoints.
 */
const allowedTopics = new Set(['mpc', 'fhe', 'psi', 'dp', 'zkp', 'ppml', 'tee', 'pir']);
const cors = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Methods': 'GET, HEAD, OPTIONS',
  'Access-Control-Allow-Headers': 'Range, If-None-Match, If-Range',
  'Access-Control-Expose-Headers': 'ETag, Content-Length, Content-Range, Accept-Ranges',
};
function respond(message, status = 400, more = {}) {
  return new Response(message, { status, headers: { ...cors, ...more } });
}
export default {
  async fetch(request, env, ctx) {
    if (request.method === 'OPTIONS') return respond(null, 204);
    if (!['GET', 'HEAD'].includes(request.method)) return respond('Method not allowed', 405);
    const url = new URL(request.url);
    if (/^\/archives\/[a-zA-Z0-9._-]+\.pmtiles$/.test(url.pathname)) {
      const key = url.pathname.slice('/archives/'.length);
      const head = await env.ATLAS_ARCHIVES.head(key);
      if (!head) return respond('Archive not found', 404);
      if (request.headers.get('If-None-Match') === head.httpEtag) {
        return respond(null, 304, { ETag: head.httpEtag });
      }
      const headers = new Headers(cors);
      headers.set('ETag', head.httpEtag);
      headers.set('Accept-Ranges', 'bytes');
      headers.set('Content-Type', 'application/octet-stream');
      headers.set('Cache-Control', 'public, max-age=300');
      headers.set('Content-Length', String(head.size));
      if (request.method === 'HEAD') return new Response(null, { headers });
      let range = request.headers.get('Range');
      const ifRange = request.headers.get('If-Range');
      if (ifRange && ifRange !== head.httpEtag) range = null;
      if (range && (!/^bytes=\d*-\d*$/.test(range) || range === 'bytes=-')) {
        return respond('Only one byte range is supported', 416, { 'Content-Range': `bytes */${head.size}` });
      }
      const parts = range?.slice(6).split('-');
      let offset = 0, length = head.size;
      if (parts) {
        if (parts[0] === '' && parts[1] !== '') {
          length = Math.min(Number(parts[1]), head.size); offset = head.size - length;
        } else {
          offset = Number(parts[0]);
          const end = parts[1] === '' ? head.size - 1 : Math.min(Number(parts[1]), head.size - 1);
          length = end - offset + 1;
        }
        if (!Number.isSafeInteger(offset) || !Number.isSafeInteger(length) || offset < 0 || offset >= head.size || length <= 0) {
          return respond('Range not satisfiable', 416, { 'Content-Range': `bytes */${head.size}` });
        }
      }
      const object = await env.ATLAS_ARCHIVES.get(key, parts ? { range: { offset, length } } : {});
      if (!object) return respond('Archive not found', 404);
      headers.set('Content-Length', String(length));
      if (parts) headers.set('Content-Range', `bytes ${offset}-${offset + length - 1}/${head.size}`);
      return new Response(object.body, { status: parts ? 206 : 200, headers });
    }
    if (!/^\/tiles\/atlas\/\d{1,2}\/\d+\/\d+$/.test(url.pathname)) return respond('Not found', 404);
    const [z, x, y] = url.pathname.split('/').slice(-3).map(Number);
    if (z > 14 || x >= 2 ** z || y >= 2 ** z) return respond('Invalid tile coordinates');
    const allowed = new Set(['topics', 'q', 'country', 'type']);
    for (const name of url.searchParams.keys()) if (!allowed.has(name)) return respond('Unknown filter');
    if ([...url.searchParams.values()].some(v => v.length > 200)) return respond('Filter too long');
    const topics = [...new Set((url.searchParams.get('topics') || '').split(',').filter(Boolean))].sort();
    if (topics.some(t => !allowedTopics.has(t))) return respond('Unknown topic');
    if (topics.length) url.searchParams.set('topics', topics.join(',')); else url.searchParams.delete('topics');
    url.searchParams.sort();
    // Immutable version salt makes a new dataset easy to invalidate without mixing filtered tiles.
    const cacheUrl = new URL(url);
    cacheUrl.searchParams.set('_dataset', env.DATASET_VERSION || 'v1');
    const cacheKey = new Request(cacheUrl, { method: 'GET' });
    const cache = caches.default;
    const cached = await cache.match(cacheKey);
    if (cached) return request.method === 'HEAD' ? new Response(null, cached) : cached;
    const origin = new URL(env.MARTIN_ORIGIN);
    origin.pathname = url.pathname.replace(/^\/tiles/, '');
    origin.search = url.search;
    const upstream = await fetch(origin, { method: request.method, headers: { Accept: 'application/x-protobuf' } });
    const headers = new Headers(upstream.headers);
    for (const [name, value] of Object.entries(cors)) headers.set(name, value);
    headers.set('Cache-Control', upstream.ok ? 'public, max-age=60' : 'no-store');
    const response = new Response(upstream.body, { status: upstream.status, headers });
    if (request.method === 'GET' && response.ok) ctx.waitUntil(cache.put(cacheKey, response.clone()));
    return response;
  },
};
