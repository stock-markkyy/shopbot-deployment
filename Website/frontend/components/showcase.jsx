import { Glyph, money, path } from './ui';

export function identity(product) {
  const name = product.card_brand && product.card_brand !== 'custom' ? product.card_brand : (product.name + ' ' + product.group).toLowerCase();
  if (name.includes('spotify')) return { brand: 'spotify', tone: '#00784d', accent: '#50ee95', scene: 0 };
  if (name.includes('youtube')) return { brand: 'youtube', tone: '#b5242c', accent: '#ff9993', scene: 1 };
  if (name.includes('nord') || name.includes('vpn')) return { brand: 'nordvpn', tone: '#1c53b7', accent: '#9bceff', scene: 2 };
  if (name.includes('capcut')) return { brand: 'capcut', tone: '#6440ab', accent: '#e4e3fa', scene: 3 };
  if (name.includes('lovable')) return { brand: 'lovable', tone: '#a82166', accent: '#ffb6e0', scene: 4 };
  if (name.includes('netflix')) return { brand: 'netflix', tone: '#b5242c', accent: '#ff8a8a', scene: 1 };
  if (name.includes('chatgpt') || name.includes('gpt') || name.includes('openai')) return { brand: 'chatgpt', tone: '#02754c', accent: '#60fba4', scene: 4 };
  if (name.includes('canva')) return { brand: 'canva', tone: '#0e6e96', accent: '#8ce3ff', scene: 3 };
  if (product.kind === 'privacy') return { brand: 'privacy', tone: '#1c53b7', accent: '#9bceff', scene: 2 };
  if (product.kind === 'streaming') return { brand: 'streaming', tone: '#00784d', accent: '#50ee95', scene: 0 };
  if (product.kind === 'creative') return { brand: 'creative', tone: '#6440ab', accent: '#e4e3fa', scene: 3 };
  if (product.kind === 'ai') return { brand: 'ai', tone: '#a82166', accent: '#ffb6e0', scene: 4 };
  return { brand: 'general', tone: '#02754c', accent: '#60fba4', scene: 0 };
}

export function Mark({ brand, uid }) {
  switch (brand) {
    case 'spotify': return <svg aria-hidden="true" viewBox="0 0 100 100" className="brand-svg-spotify"><circle cx="50" cy="50" r="48" fill="#50ee95"/><path d="M20 36Q50 25 81 41M24 51Q50 42 76 56M29 65Q50 59 70 70" fill="none" stroke="#101312" strokeWidth="7" strokeLinecap="round"/></svg>;
    case 'youtube': return <svg aria-hidden="true" viewBox="0 0 100 100"><rect x="2" y="16" width="96" height="68" rx="19" fill="#e00"/><path d="M41 34V66L68 50Z" fill="#fff"/></svg>;
    case 'nordvpn': return <svg aria-hidden="true" viewBox="0 0 100 100"><circle cx="50" cy="50" r="48" fill="#2653ee"/><path d="M9 70L34 33L42 44L54 23L91 70L63 46L68 63L53 49L41 63L39 50Z" fill="#fff"/></svg>;
    case 'capcut': return <svg aria-hidden="true" viewBox="0 0 100 100"><path d="M93 12L10 68V79H90V68L10 29V21H88V28L10 68M10 29L94 88" stroke="#fff" strokeWidth="7" fill="none"/></svg>;
    case 'lovable': return <svg aria-hidden="true" viewBox="0 0 100 100"><defs><linearGradient id={'lov-' + uid} x2=".2" y2="1"><stop stopColor="#ff7626"/><stop offset=".5" stopColor="#fc3272"/><stop offset="1" stopColor="#5552ff"/></linearGradient></defs><path fill={'url(#lov-' + uid + ')'} d="M10 90V31A22 22 0 0 1 54 31V46A24 24 0 1 1 70 90Z"/></svg>;
    case 'netflix': return <svg aria-hidden="true" viewBox="0 0 100 100"><rect x="14" y="10" width="22" height="80" rx="4" fill="#b20710"/><rect x="64" y="10" width="22" height="80" rx="4" fill="#b20710"/><path d="M14 10H36L86 90H64Z" fill="#e50914"/></svg>;
    case 'chatgpt': return <svg aria-hidden="true" viewBox="0 0 100 100"><circle cx="50" cy="50" r="44" fill="none" stroke="#60fba4" strokeWidth="8"/><circle cx="50" cy="50" r="18" fill="#60fba4"/></svg>;
    case 'canva': return <svg aria-hidden="true" viewBox="0 0 100 100"><circle cx="50" cy="50" r="46" fill="#00c4cc"/><path d="M64 36A18 18 0 1 0 64 64" fill="none" stroke="#fff" strokeWidth="10" strokeLinecap="round"/></svg>;
    default: return <Glyph kind={brand} />;
  }
}

export function cardTint(product) {
  const colour = product.card_colour;
  if (!/^#[0-9a-f]{6}$/i.test(colour)) return undefined;
  return node => {
    if (!node) return;
    node.style.setProperty('--glow', colour);
    node.style.setProperty('--dark', 'color-mix(in srgb, ' + colour + ' 24%, #060910)');
    node.style.setProperty('--c', 'color-mix(in srgb, ' + colour + ' 42%, white)');
  };
}

export function ProductMark({ product, uid }) {
  if (product.logo_url) return <svg viewBox="0 0 100 100" aria-hidden="true">
    <image href={product.logo_url} width="100" height="100" preserveAspectRatio="xMidYMid meet" />
  </svg>;
  return <Mark brand={identity(product).brand} uid={uid} />;
}

export function Tile({ product }) {
  const { brand, scene } = identity(product);
  const { name, group, term, available, image_url, id } = product;
  const title = product.choices > 1 ? product.family + ' · ' + product.choices + ' plans' : name;
  return <a className={'product-card tile' + (image_url ? ' has-listing-image' : '')}
    href={product.public_path || path('/product', id)} aria-label={'View ' + title}
    ref={cardTint(product)} data-brand={brand} data-product-tile data-group={group}
    data-search={[name, group, term, product.family, product.variant].join(' ').toLowerCase()}>
    <div className="cover">
      {image_url ? <img className="cover-photo" src={image_url} width={product.image_width}
        height={product.image_height} alt="" loading="lazy" decoding="async" /> : <>
        <div className="cover-scene" data-scene={scene} aria-hidden="true" />
        <div className="emblem" aria-hidden="true"><ProductMark product={product} uid={id} /></div>
      </>}
    </div>
    <div className="info">
      <div className="row meta"><span>{group}</span>
        <div className="meta-pills">{term && <i>{term}</i>}{!available && <i className="meta-soldout">Sold out</i>}</div>
      </div>
      <h3>{title}</h3>
      <div className="row price">
        <b>{money(product.price)} <small>USDT</small>{product.ngn && <small className="estimate">≈ ₦{Math.round(product.ngn*product.price).toLocaleString('en-US')}</small>}</b>
        <span className="go product-open" aria-hidden="true"><Diagonal /></span>
      </div>
    </div>
  </a>;
}

export function Diagonal() {
  return <svg width="44" height="44" viewBox="0 0 24 24" stroke="currentColor" fill="none" strokeWidth="1.6" aria-hidden="true"><path d="M5 19L19 5M5 5H19V19" /></svg>;
}

function term(product) {
  return product.available ? product.term || 'In stock' : 'Sold out';
}

export function Deck({ products, featured }) {
  const slides = (featured ? [featured, ...products.filter(p => p.id !== featured.id)] : products).slice(0, 5);
  const first = slides[0];
  if (!first) return null;
  return <div className="stage" data-deck-stage>
    <div className="deck" data-deck>
      <a className="pass" data-deck-pass href={first.public_path || path('/product', first.id)} aria-live="polite">
        <strong data-pass-title><ProductMark product={first} uid="hero" /><span>{first.name}</span></strong>
        <small data-pass-group>{first.group}</small>
        <div className="row"><b data-pass-price>{money(first.price)} <i>USDT</i></b><small data-pass-term>{term(first)}</small></div>
      </a>
    </div>
    <div className="controls" hidden={slides.length < 2}>
      <button type="button" data-deck-prev aria-label="Previous featured product">←</button>
      <div className="dots" data-deck-dots>
        {slides.map((p, i) => <button type="button" key={p.id} className={i ? '' : 'on'} data-deck-dot={i} aria-label={'Show ' + p.name} />)}
      </div>
      <button type="button" data-deck-next aria-label="Next featured product">→</button>
    </div>
    <div hidden data-deck-slides>
      {slides.map((p, i) => {
        const { brand, tone, accent } = identity(p);
        return <div key={p.id} className="deck-slide-data" data-href={p.public_path || path('/product', p.id)} data-title={p.name}
          data-group={p.group} data-estimate={p.ngn ? '≈ ₦'+Math.round(p.ngn*p.price).toLocaleString('en-US') : undefined} data-price={money(p.price)} data-term={term(p)} data-tone={p.card_colour || tone} data-accent={accent}>
          <ProductMark product={p} uid={'deck-' + i} />
        </div>;
      })}
    </div>
  </div>;
}
