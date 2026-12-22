import { spawn } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { createServer, request as requestBackend } from 'node:http';
import { isIP } from 'node:net';
import next from 'next';

const port = Number(process.env.PORT || 8080);
const backendPort = Number(process.env.STOREFRONT_BACKEND_PORT || 18080);
const backendHost = '127.0.0.1';
if (port === backendPort) throw new Error('Website and Flask require different listen ports');
process.env.STOREFRONT_BACKEND_ORIGIN = `http://${backendHost}:${backendPort}`;

const app = next({ dev: false, hostname: '0.0.0.0', port });
await app.prepare();
const render = app.getRequestHandler();

const flask = process.env.STOREFRONT_EXTERNAL_BACKEND === '1' ? null : spawn('gunicorn', [
  'storefront_service:create_app()', '--bind', `${backendHost}:${backendPort}`,
  '--workers', '1', '--threads', '4', '--timeout', '120',
], { stdio: 'inherit', env: { ...process.env, STOREFRONT_NEXT_FRONTEND: '1' } });

const flaskPath = /^(?:\/shop(?:\/|$)|\/healthz$|\/payments\/korapay\/return$|\/assets\/|\/images\/|\/deposit\/[^/]+\/(?:qr|status)$|\/guest\/orders\/[^/]+\/(?:qr|status)$)/;

function proxy(req, res) {
  const headers = { ...req.headers };
  delete headers.connection;
  delete headers.upgrade;
  delete headers['x-storefront-view'];
  delete headers.expect;
  delete headers['x-storefront-client-ip'];
  // Railway's public HTTP edge replaces X-Real-IP on ingress.
  const ingressIp = process.env.RAILWAY_ENVIRONMENT_ID ? req.headers['x-real-ip'] : '';
  const clientIp = isIP(ingressIp || '') ? ingressIp : req.socket.remoteAddress;
  if (isIP(clientIp || '')) headers['x-storefront-client-ip'] = clientIp;
  // Ask Flask for bytes as served. Its same-origin redirects and session cookie reach the browser.
  const upstream = requestBackend({
    hostname: backendHost, port: backendPort, method: req.method, path: req.url, headers,
  }, (response) => {
    const received = { ...response.headers };
    delete received.connection;
    res.writeHead(response.statusCode, received);
    response.pipe(res);
    response.on('error', () => res.destroy());
  });
  upstream.setTimeout(120000, () => upstream.destroy());
  upstream.on('error', () => {
    if (res.headersSent) return res.destroy();
    res.writeHead(503, { 'Content-Type': 'text/plain; charset=utf-8', 'Cache-Control': 'no-store' });
    res.end('The shop is temporarily unavailable. Please try again.');
  });
  req.on('aborted', () => upstream.destroy());
  res.on('close', () => { if (!res.writableFinished) upstream.destroy(); });
  req.pipe(upstream);
}

const server = createServer(async (req, res) => {
  try {
    res.setHeader('Strict-Transport-Security', 'max-age=31536000');
    if (!req.url?.startsWith('/') || /^\/[\/\\]/.test(req.url)) {
      res.writeHead(400).end();
      return;
    }
    const pathname = new URL(req.url, 'http://storefront.invalid').pathname;
    // Keep the apex as the only indexable storefront. Never build a
    // redirect origin from request data or forward a POST across origins.
    if (/^www\.stockmarkky\.com(?::(?:80|443))?$/i.test(req.headers.host || '') &&
        ['GET', 'HEAD'].includes(req.method)) {
      const target = new URL(req.url, 'https://stockmarkky.com');
      if (target.origin !== 'https://stockmarkky.com') {
        res.writeHead(400).end();
        return;
      }
      res.writeHead(301, { Location: target.href, 'Cache-Control': 'public, max-age=300' });
      res.end();
      return;
    }
    if (pathname === '/robots.txt') {
      res.writeHead(200, { 'Content-Type': 'text/plain; charset=utf-8' });
      res.end('User-agent: *\nAllow: /\nSitemap: https://stockmarkky.com/sitemap.xml\n');
      return;
    }
    const directory = pathname === '/sitemap.xml' || pathname === '/llms.txt' || pathname === '/google-products.xml';
    if (directory) delete req.headers.cookie;
    if (pathname === '/browse-data' || directory || flaskPath.test(pathname) || !['GET', 'HEAD'].includes(req.method)) {
      proxy(req, res);
      return;
    }
    if (!pathname.startsWith('/_next/')) {
      const nonce = randomBytes(18).toString('base64');
      req.storefrontNonce = nonce;
      res.setHeader('Content-Security-Policy', [
        "default-src 'self'", `script-src 'self' 'nonce-${nonce}'`, "style-src 'self'",
        "connect-src 'self' https://*.google-analytics.com https://*.analytics.google.com https://www.googletagmanager.com",
        "img-src 'self' https://*.google-analytics.com https://www.googletagmanager.com", "frame-ancestors 'none'", "base-uri 'none'",
        "form-action 'self' https://oauth.telegram.org",
      ].join('; '));
      res.setHeader('Referrer-Policy', 'no-referrer');
      res.setHeader('X-Content-Type-Options', 'nosniff');
      res.setHeader('X-Frame-Options', 'DENY');
    }
    await render(req, res);
  } catch {
    if (res.headersSent) return res.destroy();
    res.writeHead(503, { 'Cache-Control': 'no-store' }).end('The shop is temporarily unavailable.');
  }
});

server.listen(port, '0.0.0.0');
let stopping = false;
function stop(exitCode = 0) {
  if (stopping) return;
  stopping = true;
  server.close(() => process.exit(exitCode));
  flask?.kill('SIGTERM');
  setTimeout(() => process.exit(exitCode), 8000).unref();
}
flask?.on('error', () => stop(1));
flask?.on('exit', () => stop(1));
process.on('SIGTERM', () => stop());
process.on('SIGINT', () => stop());
