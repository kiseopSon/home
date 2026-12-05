import { createHash, timingSafeEqual } from 'node:crypto';
import { createServer } from 'node:http';
import { isIP } from 'node:net';
import { Readable } from 'node:stream';
import { pipeline } from 'node:stream/promises';
import { resolve } from 'node:path';
import worker from '../dist/server/index.js';
import { openDatabase } from './database.mjs';
import { ListingRewriter } from './html-rewriter.mjs';

process.umask(0o077);
globalThis.HTMLRewriter = ListingRewriter;

const {
  HOST = '127.0.0.1', PORT = '8787', DATABASE_PATH = './data/observatory.sqlite',
  ADMIN_USERNAME = 'admin', ADMIN_PASSWORD, PUBLIC_ORIGIN,
  TRUST_LOOPBACK_PROXY, HOURLY_COLLECTION = 'true',
} = process.env;

if (!ADMIN_PASSWORD || ADMIN_PASSWORD.length < 16 || ADMIN_USERNAME.includes(':')) {
  throw new Error('Set ADMIN_PASSWORD to at least 16 characters and use a username without a colon.');
}
const configuredOrigin = PUBLIC_ORIGIN ? new URL(PUBLIC_ORIGIN) : null;
if (configuredOrigin && (!['http:', 'https:'].includes(configuredOrigin.protocol) ||
    configuredOrigin.origin !== PUBLIC_ORIGIN)) {
  throw new Error('PUBLIC_ORIGIN must be an HTTP(S) origin with no trailing slash.');
}
if (!Number.isInteger(Number(PORT)) || Number(PORT) < 1 || Number(PORT) > 65535) {
  throw new Error('PORT must be between 1 and 65535.');
}
if (TRUST_LOOPBACK_PROXY === 'true' && !configuredOrigin) {
  throw new Error('Set PUBLIC_ORIGIN when trusting a loopback reverse proxy.');
}

const owner = 'local-admin';
const database = openDatabase(resolve(DATABASE_PATH));
const env = { ...process.env, DB: database, ADMIN_USER_ID: owner };
const jobs = new Set();
const context = {
  waitUntil(promise) {
    const tracked = Promise.resolve(promise).catch(error => {
      console.error('Background operation failed:', error.name);
    }).finally(() => jobs.delete(tracked));
    jobs.add(tracked);
  },
};

const digest = value => createHash('sha256').update(value).digest();
const expected = digest(`${ADMIN_USERNAME}:${ADMIN_PASSWORD}`);
const authenticated = value => value?.startsWith('Basic ') &&
  timingSafeEqual(digest(Buffer.from(value.slice(6), 'base64')), expected);
const normalizedIp = value => typeof value === 'string' ? value.replace(/^::ffff:/i, '') : '';
function clientIp(req) {
  const peer = normalizedIp(req.socket.remoteAddress);
  if (TRUST_LOOPBACK_PROXY === 'true' && ['127.0.0.1', '::1'].includes(peer)) {
    const forwarded = normalizedIp(req.headers['x-real-ip']);
    return isIP(forwarded) ? forwarded : '';
  }
  return peer;
}

const bodyLimit = 5_500_000;
const server = createServer(async (req, res) => {
  try {
    if (!req.url?.startsWith('/') || req.url.startsWith('//') || req.url.includes('\\')) {
      res.writeHead(400).end();
      return;
    }
    const origin = configuredOrigin?.origin ?? new URL('http://' + req.headers.host).origin;
    const url = new URL(req.url, origin);
    const auth = req.headers.authorization;
    const bearerAllowed = url.pathname === '/api/collect' && req.method === 'POST' &&
      env.COLLECT_TOKEN && auth?.startsWith('Bearer ') &&
      timingSafeEqual(digest(auth.slice(7)), digest(env.COLLECT_TOKEN));
    if (!authenticated(auth) && !bearerAllowed) {
      res.writeHead(401, {
        'WWW-Authenticate': 'Basic realm="Hiring Observatory", charset="UTF-8"',
        'Cache-Control': 'no-store',
      }).end('Authentication required.');
      return;
    }

    if (!['GET', 'HEAD'].includes(req.method) &&
        ((req.headers.origin && req.headers.origin !== origin) || req.headers['sec-fetch-site'] === 'cross-site')) {
      res.writeHead(403, { 'Cache-Control': 'no-store' }).end('Request origin is not allowed.');
      return;
    }

    const headers = new Headers(req.headers);
    for (const header of ['oai-authenticated-user-id', 'cf-connecting-ip', 'authorization']) {
      headers.delete(header);
    }
    if (bearerAllowed) headers.set('authorization', auth);
    else headers.set('oai-authenticated-user-id', owner);
    headers.set('cf-connecting-ip', clientIp(req));

    const options = { method: req.method, headers };
    if (!['GET', 'HEAD'].includes(req.method)) {
      const chunks = [];
      let bytes = 0;
      for await (const chunk of req.iterator({ destroyOnReturn: false })) {
        bytes += chunk.length;
        if (bytes > bodyLimit) {
          res.writeHead(413, { Connection: 'close' }).end('Request body exceeds the limit.');
          req.resume();
          return;
        }
        chunks.push(chunk);
      }
      if (bytes) options.body = Buffer.concat(chunks);
    }
    const response = await worker.fetch(new Request(url, options), env, context);
    res.writeHead(response.status, Object.fromEntries(response.headers));
    if (response.body && req.method !== 'HEAD') await pipeline(Readable.fromWeb(response.body), res);
    else res.end();
  } catch (error) {
    if (res.destroyed) return;
    console.error('Request failed:', error.name);
    if (!res.headersSent) res.writeHead(500, { 'Cache-Control': 'no-store' }).end('Internal error.');
    else res.destroy();
  }
});

async function scheduledCollection() {
  const request = new Request('http://localhost/mcp', {
    method: 'POST',
    headers: { 'oai-authenticated-user-id': owner, 'Content-Type': 'application/json' },
    body: JSON.stringify({
      jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name: 'collect_jobs', arguments: {} },
    }),
  });
  const reply = await (await worker.fetch(request, env, context)).json();
  const output = { timestamp: new Date().toISOString(), operation: 'collect_jobs' };
  if (reply.result?.content?.[0]?.text) {
    console.log(JSON.stringify({ ...output, ...JSON.parse(reply.result.content[0].text) }));
  } else {
    console.error(JSON.stringify({ ...output, error: reply.error?.message ?? 'Unexpected response' }));
  }
}

let hour = Math.floor(Date.now() / 3_600_000);
let collecting = false;
const timer = HOURLY_COLLECTION === 'true' ? setInterval(() => {
  const current = Math.floor(Date.now() / 3_600_000);
  if (current <= hour || collecting) return;
  hour = current;
  collecting = true;
  context.waitUntil(scheduledCollection().finally(() => { collecting = false; }));
}, 5000) : null;

server.listen(Number(PORT), HOST, () => {
  console.log(`Hiring Observatory listening on http://${HOST}:${PORT}`);
});
for (const signal of ['SIGINT', 'SIGTERM']) {
  process.once(signal, () => {
    clearInterval(timer);
    server.close(async () => {
      await Promise.all(jobs);
      database.close();
    });
  });
}
