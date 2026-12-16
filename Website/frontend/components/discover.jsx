import { Action, Breadcrumbs, Heading } from './ui';
import { Tile } from './showcase';

export function Collection({ collection, products, maintenance, kind }) {
  return <div className="wrap page">
    <Breadcrumbs links={[[ 'Home', '/' ], [ 'Shop', '/catalogue' ]]} current={collection} />
    <Heading title={collection}>{kind === 'brand' ? 'Available plans and subscriptions' : 'Compare digital products and plans'} · Prices in USDT</Heading>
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
    <div className="button-row"><Action href="/catalogue">Browse products</Action>
      {article === 'finding-a-digital-order' && <Action href="/guest/orders">Find guest order</Action>}
      <Action href="/help">Get help</Action></div>
  </div>;
}
