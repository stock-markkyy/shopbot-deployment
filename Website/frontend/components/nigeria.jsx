import { useState } from 'react';
import { Breadcrumbs, Heading, money, stockLabel } from './ui';
import { collectionCopy, nigeriaSubject, naira, planMonths, priceFacts } from './collections';
import styles from './nigeria.module.css';

function PriceRow({ product: p, rate, paused }) {
  const total = p.price * p.min;
  const months = planMonths(p);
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
  const { first, best, summary, monthly } = priceFacts({products, maintenance, estimate_rate:rate});
  const subject = nigeriaSubject(brand, products);
  const links = [['Home', '/'], ...(brand ? [['Nigeria price guide', '/nigeria']] : [])];
  return <div className="wrap page">
    <Breadcrumbs links={links} current={brand || 'Nigeria price guide'} />
    <Heading title={subject + ' prices in Nigeria'}>
      {brand ? collectionCopy({collection: brand, products, kind:'brand'}) :
        'Compare AI tools, streaming plans, design software and VPNs by the total cost of each subscription. Available plans appear first.'}
    </Heading>
    {brand && <section id="price">
      <h2>How much does {subject} cost in Nigeria?</h2>
      <p>{summary} {first && <><a className="text-link" href={first.public_path}>Check plan details</a>
        {first.delivery_minutes > 0 && <> · Estimated delivery in {first.delivery_minutes} minutes after payment</>}.</>}</p>
      {best && <p>Among available single plans with a stated term in months or years, <a className="text-link" href={best.public_path}>{best.name}</a> has the lowest average monthly cost
        {' '}({monthly.toFixed(2)} USD{rate ? ', about ' + naira(monthly * rate) : ''}). You pay {money(best.price)} USD upfront for {best.term}. Features and eligibility can differ.</p>}
    </section>}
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
      {brand?.toLowerCase() === 'chatgpt' && <>
        <h3 id="api">Does ChatGPT Plus include API credits?</h3>
        <p>No. OpenAI bills API usage separately. If you need an API for an app, a Plus subscription alone will not cover that usage. See <a className="text-link" href="https://help.openai.com/en/articles/6950777-what-is-chatgpt-plus">OpenAI’s Plus guide</a>.</p>
        {products.some(p => p.safety_notice) && <><h3>Should I paste my session data to activate a code?</h3>
          <p>No. Stop if an activation page asks for session data. It can give someone access to your account. <a className="text-link" href="/help#support-contact">Contact support</a> before proceeding.</p></>}
      </>}
      {brand?.toLowerCase() === 'telegram' && <>
        <h3 id="gift">How long does a Telegram Premium gift last?</h3>
        <p><a className="text-link" href="https://telegram.org/faq_premium">Telegram’s Premium FAQ</a> lists prepaid gifts of 3, 6 and 12 months. Check the table for the terms Stock Markky currently offers. Confirm the recipient before sending a gift.</p>
      </>}
      <h3 id="naira">Can I pay in naira with KoraPay as a guest?</h3>
      <p>No. To use KoraPay, sign in with a Nigerian profile and check whether it appears at checkout. The naira figures above are estimates. For USDT payments, Stock Markky uses 1 USDT per USD.</p>
      <h3 id="delivery">Where will I find my purchase?</h3>
      <p>After fulfilment, open Orders in the account you used at checkout. If you checked out as a guest, use the private link in your receipt.</p>
      <div className="button-row">{guides.map(slug =>
        <a className="text-link" key={slug} href={'/blog/' + slug}>{slug.startsWith('paying-') ? 'Payment' : 'Activation'} guide →</a>)}
        <a className="text-link" href={brand ? '/nigeria' : '/catalogue'}>{brand ? 'All Nigeria prices' : 'Full catalogue'} →</a></div>
    </section>
  </div>;
}
