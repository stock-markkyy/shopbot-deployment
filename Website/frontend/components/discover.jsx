import { Action, Breadcrumbs, Heading, money } from './ui';
import { collectionCopy } from './collections';
import { Tile } from './showcase';

export function Collection({ collection, products, kind, maintenance, context }) {
  const parent = products[0];
  const children = new Map(products.filter(p => p.subgroup_path && !p.seo_hidden).map(p => [p.subgroup_path, p.subgroup]));
  const listed = products.filter(p => !p.seo_hidden && !p.safety_notice);
  const available = listed.filter(p => p.available);
  const example = available.reduce((best, p) => !best || p.price * p.min < best.price * best.min ? p : best, null);
  const brand = kind === 'brand';
  return <div className="wrap page">
    <Breadcrumbs links={[[ 'Home', '/' ], [ 'Shop', '/catalogue' ], ...(kind === 'subgroup' ? [[parent.group, parent.category_path]] : [])]} current={collection} />
    <Heading title={brand ? collection + ' plans at ' + context.shop_name : collection}>
      {collectionCopy({collection, products, kind})}
    </Heading>
    {kind === 'category' && children.size > 0 && <nav className="shop-pills" aria-label={collection + ' subgroups'}>
      {[...children].map(([path, title]) => <a href={path} key={path}>{title}</a>)}
    </nav>}
    {!maintenance && listed.length > 0 && (example ?
      <p>{context.shop_name} has {available.length} {collection} {available.length === 1 ? 'option' : 'options'} available.
        {' '}Orders start at {money(example.price * example.min)} USD for {example.min > 1 ? example.min + ' × ' : ''}
        <a className="text-link" href={example.public_path}>{example.name}</a>. Check the listing for delivery and warranty details.</p> :
      <p>{collection} plans are currently unavailable at {context.shop_name}. Open a listing and sign in for a restock alert.</p>)}
    {maintenance && <p className="notice">Checkout is temporarily paused. You can still browse.</p>}
    {context.country === 'NG' && brand && products.some(p => !p.seo_hidden) && <p><a className="text-link" href={parent.brand_path.replace('/brand/', '/nigeria/')}>Compare {collection} prices in Nigeria</a></p>}
    <div className="bento-grid">{products.map(p => <Tile key={p.id} product={p} />)}</div>
    <div className="button-row"><Action href="/catalogue">Browse all products</Action><Action href="/blog">Buying guides</Action></div>
  </div>;
}

export function Guides({ context, article, guides, brands = [] }) {
  const chatgpt = brands.find(b => b.name.toLowerCase() === 'chatgpt');
  const guide = guides[article];
  return <div className="wrap page compact-page">
    <Breadcrumbs links={guide ? [['Home','/'],['Buying guides','/blog']] : [['Home','/']]} current={guide?.title || 'Buying guides'} />
    <Heading title={guide?.title || 'Buying guides'}>{guide?.intro || 'Choosing a plan and getting your digital purchase.'}</Heading>
    {guide ? <article>{guide.sections.map(([heading, copy]) =>
      <section className="store-section" key={heading}><h2>{heading}</h2><p>{copy}</p></section>)}</article> :
      Object.entries(guides).map(([key, item]) => <section className="store-section card" key={key}>
        <h2><a href={'/blog/' + key}>{item.title}</a></h2><p>{item.intro}</p>
        <Action href={'/blog/' + key}>Read guide</Action>
      </section>)}
    <div className="button-row">{context.country === 'NG' && article?.endsWith('-in-nigeria') && <><Action href="/nigeria">Compare prices in Nigeria</Action><Action href="/help#support-contact">Contact support</Action></>}{guide?.product_path && <Action href={guide.product_path}>View plan and stock</Action>}<Action href="/catalogue">Browse products</Action>
      {article === 'choosing-a-chatgpt-plan' && chatgpt && <Action href={chatgpt.path}>See ChatGPT prices and availability</Action>}
      {article === 'choosing-a-chatgpt-plan' && <Action href="https://chatgpt.com/pricing/">Check plans on ChatGPT ↗</Action>}
      {article === 'finding-a-digital-order'  && <Action href="/guest/orders">Find guest order</Action>}
      <Action href="/help">Get help</Action></div>
  </div>;
}

export function About({ context, telegram_url, email_url, support_email }) {
  const name = context.shop_name;
  return <div className="wrap page compact-page">
    <Breadcrumbs links={[[ 'Home', '/' ]]} current={'About ' + name} />
    <Heading title={'About ' + name}>Stockmarkky.com is the online store for {name}. We sell digital subscriptions for AI tools, streaming services, design software and VPNs.</Heading>
    <section className="store-section card">
      <h2>Who sells the plans?</h2>
      <p>When you order on stockmarkky.com, {name} handles checkout, digital delivery and order support. The brand on a listing identifies the service you’re buying. Check whether a plan uses your existing account or includes a separate account.</p>
      <h2>What can I buy at {name}?</h2>
      <p>Browse AI tools, video editing software, streaming plans and VPN subscriptions. Each product page shows the price in USD (1 USD = 1 USDT at checkout) and whether you can order it now. A sold-out plan stays visible so you can check its details before it returns.</p>
      <p>Before you pay, check the plan length, supported region and activation instructions. For example, a separate account won’t carry over the history from your own account.</p>
      <Action href="/catalogue">Explore products</Action>
    </section>
    <section className="store-section card">
      <h2>What is the store wallet for?</h2>
      <p>Use your wallet balance to pay for products at {name}. Where direct payment is available, you can pay for a single order without adding funds to your wallet. We do not offer investments, sell shares or pay returns on wallet balances.</p>
      <h2>How digital delivery works</h2>
      <p>We deliver online without physical shipping or postage fees. Once your order is fulfilled, sign in and open Orders to see your purchase. If you used guest checkout, follow the private receipt link sent to your email. Keep that link and any activation codes private.</p>
      <div className="button-row"><Action href="/blog/finding-a-digital-order">Find an order</Action><Action href="/help#support-contact">Contact support</Action></div>
    </section>
    <section id="returns" className="store-section card" style={{ scrollMarginTop: "7rem" }}>
      <h2>Replacements and refunds</h2>
      <p>In Nigeria, we don’t accept returns for a change of mind after digital delivery. We review faulty purchases separately. This policy does not affect your statutory rights.</p>
      <p>Each plan has its own terms. Check the listing for warranty coverage before you order. If something goes wrong, open your receipt and look for “Request a replacement”. For help with a refund, <a className="text-link" href="/help#support-contact">contact support</a> with the order reference and a description of the issue.</p>
    </section>
    <section className="store-section card">
      <h2>How can I check a message from {name}?</h2>
      <p>Open <a className="text-link" href="/">stockmarkky.com</a> directly and check your order in Orders or your guest receipt. If a message promises profits or asks for another payment, check with <a href="/help#support-contact" className="text-link">store support</a> before you act.</p>
      {email_url && <p>Email <a className="text-link" href={email_url}>{support_email}</a></p>}
      {telegram_url && <p><a className="text-link" href={telegram_url} rel="noopener noreferrer">Contact the store on Telegram</a></p>}
      <p>Share your order reference only. Keep your password, sign-in code, browser session data and private receipt link to yourself.</p>
    </section>
    <section className="store-section card">
      <h2>Community and reviews</h2>
      <p>Join the <a className="text-link" href={context.community} target="_blank" rel="noopener noreferrer">{name} Telegram group (@stockmarkkyygroup)</a> for general questions about plans. Anyone in the group can read your messages. For help with an order, use <a className="text-link" href="/help#support-contact">private support</a>.</p>
      <p>Shoppers can review a purchase from their receipt after delivery. Product pages show approved reviews linked to purchases. We welcome honest feedback about what worked and what could improve.</p>
      {context.trust && <a className="text-link" href={context.trust} target="_blank" rel="noopener noreferrer">Visit {name} on Trustpilot ↗</a>}
    </section>
  </div>;
}
