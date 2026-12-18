import { useState } from 'react';
import { Breadcrumbs, Heading, money, stockLabel } from './ui';
import { collectionCopy, nigeriaSubject } from './collections';
import styles from './nigeria.module.css';

function naira(value) {
  return '₦' + Math.round(value).toLocaleString('en-US');
}

function PriceRow({ product: p, rate, paused }) {
  const total = p.price * p.min;
  const term = /^(\d+) (month|year)s?$/.exec(p.term);
  const months = term && Number(term[1]) * (term[2] === 'year' ? 12 : 1);
  return <li className={styles.row}>
    <div><a className="text-link" href={p.public_path}>{p.name}</a>
      <small>{[p.group, p.term, p.min > 1 && p.min + ' units minimum'].filter(Boolean).join(' · ')}</small></div>
    <div><strong>{rate ? '≈ ' + naira(total * rate) : money(total) + ' USD'}</strong>
      {rate && <small>{money(total)} USD</small>}</div>
    <div>{months > 1 ? <small>≈ {rate ? naira(total * rate / months) : (total / months).toFixed(2) + ' USD'}/month</small> : null}
      <strong>{paused ? 'Checkout paused' : p.safety_notice ? 'Check safety advice' : stockLabel(p)}</strong></div>
  </li>;
}

export function Nigeria({ context, guides, products, brand, maintenance, estimate_rate: rate }) {
  const [query, setQuery] = useState('');
  const [availableOnly, setAvailableOnly] = useState(false);
  const brands = [...new Map(products.filter(p => p.brand_path).map(p => [p.brand_path, p.brand_name]))]
    .sort((a, b) => a[1].localeCompare(b[1], 'en'));
  const rows = products.filter(p => (!availableOnly || (p.available && !p.safety_notice)) &&
    [p.name, p.group, p.brand_name, p.term].join(' ').toLowerCase().includes(query.trim().toLowerCase()));
  const first = products.find(p => p.available && !p.safety_notice);
  const subject = nigeriaSubject(brand, products);
  const links = [['Home', '/'], ...(brand ? [['Nigeria price guide', '/nigeria']] : [])];
  return <div className="wrap page">
    <Breadcrumbs links={links} current={brand || 'Nigeria price guide'} />
    <Heading title={subject + ' prices in Nigeria'}>
      {brand ? collectionCopy({collection: brand, products, kind:'brand'}) :
        'Compare AI tools, streaming plans, design software and VPNs by the total cost of each subscription. Available plans appear first.'}
    </Heading>
    {brand && first && !maintenance && <p>Available {brand} plans start at {money(first.price * first.min)} USD
      {rate ? ' (about ' + naira(first.price * first.min * rate) + ')' : ''} for <a className="text-link" href={first.public_path}>{first.name}</a>.</p>}
    <p>{rate ? (context.reference_date ? 'Reference rate on ' + context.reference_date + ' · ' : 'Naira estimates use the store rate of ') + Number(rate).toLocaleString('en-US',{maximumFractionDigits:4}) + ' NGN per USD. ' : 'Naira estimates are currently unavailable. '}
      Prices cover the full term and minimum order. Monthly figures divide that total by the number of months. Check the final amount at checkout.</p>
    {!brand && brands.length > 0 && <nav className="shop-pills" aria-label="Nigeria prices by brand">
      {brands.map(([path, name]) => <a key={path} href={path.replace('/brand/', '/nigeria/')}>{name}</a>)}
    </nav>}
    <section className="store-section card">
      <div className={styles.filters}>
        <input type="search" placeholder="Search by plan or duration" aria-label="Search prices" value={query} onChange={e=>setQuery(e.target.value)} />
        {!maintenance && <label><input type="checkbox" checked={availableOnly} onChange={e=>setAvailableOnly(e.target.checked)} /> Available only</label>}
      </div>
      <p aria-live="polite">{rows.length ? rows.length + (rows.length === 1 ? ' plan' : ' plans') : 'No matching plans. Try another search or browse all products.'}</p>
      <ul className={styles.list}>{rows.map(p => <PriceRow key={p.id} product={p} rate={rate} paused={maintenance} />)}</ul>
    </section>
    <section className="store-section card">
      <h2>How to buy {brand ? subject : 'a subscription'} in Nigeria</h2>
      <p>Open a plan to confirm its term and whether it works with your account in Nigeria. A naira estimate alone does not establish regional eligibility.</p>
      <p>For naira checkout, sign in with a Nigerian profile and look for KoraPay among the available methods. If you pay in USDT, the store uses 1 USDT per USD. Once your order is fulfilled, open Orders or your private guest receipt.</p>
      <div className="button-row">{guides.map(slug =>
        <a className="text-link" key={slug} href={'/blog/' + slug}>{slug.startsWith('paying-') ? 'Payment' : 'Activation'} guide →</a>)}
        <a className="text-link" href={brand ? '/nigeria' : '/catalogue'}>{brand ? 'All Nigeria prices' : 'Full catalogue'} →</a></div>
    </section>
  </div>;
}
