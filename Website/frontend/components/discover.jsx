import { Action, Breadcrumbs, Heading } from './ui';
import { collectionCopy } from './collections';
import { Tile } from './showcase';

export function Collection({ collection, products, kind, maintenance, context }) {
  const parent = products[0];
  const children = new Map(products.filter(p => p.subgroup_path && !p.seo_hidden).map(p => [p.subgroup_path, p.subgroup]));
  const available = products.filter(p => p.available).length;
  return <div className="wrap page">
    <Breadcrumbs links={[[ 'Home', '/' ], [ 'Shop', '/catalogue' ], ...(kind === 'subgroup' ? [[parent.group, parent.category_path]] : [])]} current={collection} />
    <Heading title={collection}>{collectionCopy({collection, products, kind})}</Heading>
    {kind === 'category' && children.size > 0 && <nav className="shop-pills" aria-label={collection + ' subgroups'}>
      {[...children].map(([path, title]) => <a href={path} key={path}>{title}</a>)}
    </nav>}
    <p>{context.shop_name} · Prices in USD · {available ? available + ' of ' + products.length + ' available to order' : 'Currently sold out'}</p>
    {!available && <p>Open a listing and sign in for a restock alert, or browse other products.</p>}
    {maintenance && <p className="notice">Checkout is temporarily paused. You can still browse.</p>}
    <div className="bento-grid">{products.map(p => <Tile key={p.id} product={p} />)}</div>
    <div className="button-row"><Action href="/catalogue">Browse all products</Action><Action href="/blog">Buying guides</Action></div>
  </div>;
}

export function Guides({ article, guides }) {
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
    <div className="button-row">{guide?.product_path && <Action href={guide.product_path}>View plan and stock</Action>}<Action href="/catalogue">Browse products</Action>
      {article === 'choosing-a-chatgpt-plan' && <Action href="https://chatgpt.com/pricing/">Check plans on ChatGPT ↗</Action>}
      {article === 'finding-a-digital-order'  && <Action href="/guest/orders">Find guest order</Action>}
      <Action href="/help">Get help</Action></div>
  </div>;
}

export function About({ context }) {
  const name = context.shop_name;
  return <div className="wrap page compact-page">
    <Breadcrumbs links={[[ 'Home', '/' ]]} current={'About ' + name} />
    <Heading title={'About ' + name}>{name} is a digital subscription store. Our web address is stockmarkky.com. You may also see our name written as Stockmarkky.</Heading>
    <section className="store-section card">
      <h2>What you can buy</h2>
      <p>Browse AI tools, video editing software, streaming plans and VPN subscriptions. Each product page shows the price in USD (1 USD = 1 USDT at checkout) and whether you can order it now. A sold-out plan stays visible so you can check its details before it returns.</p>
      <p>Before you pay, check the plan length, account type, supported region and activation instructions. A product name identifies the service. For questions about a purchase from {name}, contact our store support.</p>
      <Action href="/catalogue">Explore products</Action>
    </section>
    <section className="store-section card">
      <h2>How digital delivery works</h2>
      <p>We deliver online without physical shipping or postage fees. Once your order is fulfilled, sign in and open Orders to see your purchase. If you used guest checkout, follow the private receipt link sent to your email. Keep that link and any activation codes private.</p>
      <div className="button-row"><Action href="/blog/finding-a-digital-order">Find an order</Action><Action href="/help#support-contact">Contact support</Action></div>
    </section>
    <section className="store-section card">
      <h2>Replacements and refunds</h2>
      <p>Each plan has its own terms. Check the listing for warranty coverage before you order. If something goes wrong, open your receipt and look for “Request a replacement”. For help with a refund, <a className="text-link" href="/help#support-contact">contact support</a> with the order reference and a description of the issue.</p>
    </section>
    <section className="store-section card">
      <h2>Customer experiences</h2>
      <p>Shoppers can review a purchase from their receipt after delivery. Product pages show approved reviews linked to purchases. We welcome honest feedback about what worked and what could improve.</p>
      {context.trust && <a className="text-link" href={context.trust} target="_blank" rel="noopener noreferrer">Visit {name} on Trustpilot ↗</a>}
    </section>
  </div>;
}
