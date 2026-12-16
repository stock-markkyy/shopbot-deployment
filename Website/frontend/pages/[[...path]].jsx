import { Storefront } from '../components/layout';
import { metadata } from '../components/seo';
import { pages } from '../components/pages';

export async function getServerSideProps({ req, res, resolvedUrl }) {
  res.setHeader('Cache-Control', 'private, no-store');
  const props = { nonce: req.storefrontNonce || null };
  try {
    const origin = process.env.STOREFRONT_BACKEND_ORIGIN;
    const url = new URL(resolvedUrl, origin);
    if (url.origin !== origin) throw new Error('Invalid storefront route');
    const upstream = await fetch(url, {
      headers: { cookie: req.headers.cookie || '', 'X-Storefront-View': 'next' },
      redirect: 'manual',
      cache: 'no-store',
      signal: AbortSignal.timeout(115000),
    });
    const cookies = upstream.headers.getSetCookie();
    if (cookies.length) res.setHeader('Set-Cookie', cookies);
    const location = upstream.headers.get('location');
    if (upstream.status >= 300 && upstream.status < 400 && location) {
      const destination = new URL(location, origin);
      if (destination.origin !== origin) throw new Error('Unexpected view redirect');
      res.statusCode = upstream.status;
      res.setHeader('Location', destination.pathname + destination.search + destination.hash);
      res.end();
      return { props };
    }
    if (!upstream.headers.get('content-type')?.startsWith('application/json')) {
      throw new Error('Storefront view response unavailable');
    }
    const { view, context, data } = await upstream.json();
    if (data.countries && !context.country) {
      try {
        const ip = String(req.headers['x-forwarded-for'] || req.socket.remoteAddress || '').split(',').pop().trim();
        const geo = await import('geoip-country');
        const country = geo.default.lookup(ip)?.country;
        if (country && data.countries[country]) data.suggested = country;
      } catch { /* A manual selection is always available. */ }
    }
    if (!pages[view]) throw new Error('Unknown storefront view');
    res.statusCode = upstream.status;
    const seo = metadata(view, data, context.shop_name, pages[view].title(data),
      ['q', 'stock', 'sort', 'group'].some(key => url.searchParams.has(key)));
    if (seo.hidden || upstream.status >= 400) res.setHeader('X-Robots-Tag', 'noindex, follow');
    const verification = view === 'index' ? process.env.GOOGLE_SITE_VERIFICATION || null : null;
    return { props: { ...props, view, context, data, seo, verification } };
  } catch {
    res.statusCode = 503;
    res.setHeader('X-Robots-Tag', 'noindex');
    return { props: {
      ...props, view: 'error', data: { code: 503 }, context: { shop_name: 'Stock Markkyy' },
    } };
  }
}

export default function Page({ view, context, data, seo, nonce, verification }) {
  if (!view) return null;
  const screen = pages[view];
  return <Storefront nonce={nonce} seo={seo} verification={verification} context={context} screen={screen} data={data} />;
}
