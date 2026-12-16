import { useEffect, useState } from 'react';

// Only load the tag on public canonical pages. Receipts may contain private
// delivery data, so forward a minimal event on the next public page instead.
export function Analytics({ id, canonical, purchase, product, nonce }) {
  const [choice, setChoice] = useState('');
  const valid = /^G-[A-Z0-9]{5,20}$/.test(id || '');
  const key = 'shop.analytics.' + id;
  useEffect(() => {
    if (!valid) return;
    try {
      const saved = localStorage.getItem(key);
      setChoice(saved || 'ask');
      if (saved !== 'yes') return;
      const queue = key + '.sales';
      const events = JSON.parse(localStorage.getItem(queue) || '{}');
      if (purchase) {
        const token = purchase.transaction_id;
        if (!events[token] && !localStorage.getItem(key + '.' + token)) {
          events[token] = { time: Date.now(), item: purchase.items[0] };
          localStorage.setItem(queue, JSON.stringify(events));
        }
      }
      if (!canonical || window.location.search || window.location.hash || window.shopMetrics) return;
      window.shopMetrics = true;
      const tag = document.createElement('script');
      tag.src = 'https://www.googletagmanager.com/gtag/js?id=' + id;
      tag.async = true;
      tag.nonce = nonce;
      tag.referrerPolicy = 'no-referrer';
      window.dataLayer = window.dataLayer || [];
      function track() { window.dataLayer.push(arguments); }
      track('consent', 'default', { analytics_storage:'granted', ad_storage:'denied',
        ad_user_data:'denied', ad_personalization:'denied' });
      track('js', new Date());
      track('config', id, { page_location:canonical, page_referrer:'', allow_google_signals:false,
        allow_ad_personalization_signals:false });
      if (product) track('event', 'view_item', { items:[{item_id:product.id, item_name:product.name}] });
      tag.onload = () => {
        if (localStorage.getItem(key) !== 'yes') return;
        for (const [token, event] of Object.entries(events)) {
          if (Date.now() - event.time < 86400000 && !localStorage.getItem(key + '.' + token)) {
            track('event', 'purchase', { transaction_id:token, items:[event.item] });
            localStorage.setItem(key + '.' + token, String(Date.now()));
          }
        }
        localStorage.removeItem(queue);
        for (const k of Object.keys(localStorage)) {
          if (k.startsWith(key + '.') && Number(localStorage.getItem(k)) < Date.now()-172800000)
            localStorage.removeItem(k);
        }
      };
      document.head.appendChild(tag);
    } catch { /* Storage can be unavailable. Shopping still works. */ }
  }, [id, canonical, valid, key, purchase, product, nonce]);
  if (!valid || !canonical || !choice) return null;
  function choose(value) {
    try {
      localStorage.setItem(key, value);
      if (value === 'no') {
        window['ga-disable-' + id] = true;
        for (const k of Object.keys(localStorage)) if (k.startsWith(key + '.')) localStorage.removeItem(k);
        for (const c of document.cookie.split(';')) {
          const name = c.split('=')[0].trim();
          if (/^_ga($|_)/.test(name)) for (const d of ['', '; Domain=stockmarkky.com'])
            document.cookie = name + '=; Max-Age=0; Path=/' + d;
        }
      }
      setChoice(value);
      if (value === 'yes') window.location.reload();
    } catch { setChoice('no'); }
  }
  return <div className="wrap store-section">{choice === 'ask' ?
    <section className="card" aria-label="Optional analytics">
      <h2>Help improve the shop</h2>
      <p>Allow Google Analytics cookies to measure public page views, products viewed and purchases? We leave out account details, receipt links and delivery contents. Change this choice here anytime.</p>
      <div className="button-row"><button className="button" onClick={()=>choose('no')}>Decline</button>
      <button className="button" onClick={()=>choose('yes')}>Allow analytics</button></div>
    </section> : <button className="text-link" onClick={()=>setChoice('ask')}>Analytics preferences · {choice==='yes'?'On':'Off'}</button>}</div>;
}
