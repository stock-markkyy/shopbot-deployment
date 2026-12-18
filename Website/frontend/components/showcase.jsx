import { Arrow, Glyph, money, path, stockLabel } from './ui';

export function identity(product) {
  const name = product.card_brand && product.card_brand !== 'custom' ? product.card_brand : (product.name + ' ' + product.group).toLowerCase();
  if (name.includes('spotify')) return { brand: 'spotify', tone: '#00784d', accent: '#50ee95', scene: 0 };
  if (name.includes('youtube')) return { brand: 'youtube', tone: '#b5242c', accent: '#ff9993', scene: 1 };
  if (name.includes('telegram')) return { brand: 'telegram', tone: '#126eaf', accent: '#96e3ff', scene: 4 };
  if (name.includes('surfshark')) return { brand: 'surfshark', tone: '#087678', accent: '#80f8ec', scene: 2 };
  if (/\bnord[ -]?vpn\b/.test(name)) return { brand: 'nordvpn', tone: '#1c53b7', accent: '#9bceff', scene: 2 };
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
    case 'telegram': return <svg aria-hidden="true" viewBox="0 0 100 100"><circle cx="50" cy="50" r="48" fill="#209ee5"/><path fill="white" d="M19 48 78 24Q83 22 82 28L72 76Q71 81 66 78L45 63Q42 61 46 57L68 36 37 56Q34 58 30 56L19 52Q14 50 19 48Z"/><path fill="#ffe690" d="M76 64 81 75 94 76 84 85 87 97 76 90 65 97 68 85 58 76 71 75Z"/></svg>;
    case 'surfshark': return <svg aria-hidden="true" viewBox="0 0 100 100"><path fill="#12b8b6" d="M50 2 91 17V46Q90 79 50 98 10 79 9 46V17Z"/><path fill="#fff" d="M69 25Q55 17 40 22C23 28 22 44 35 51L55 60Q62 66 50 69 38 70 29 61L24 73Q39 84 55 80C75 76 77 57 61 50L42 41Q34 35 46 33 57 31 66 38Z"/></svg>;
    case 'spotify': return <svg aria-hidden="true" viewBox="0 0 100 100" className="brand-svg-spotify"><circle cx="50" cy="50" r="48" fill="#50ee95"/><path d="M20 36Q50 25 81 41M24 51Q50 42 76 56M29 65Q50 59 70 70" fill="none" stroke="#101312" strokeWidth="7" strokeLinecap="round"/></svg>;
    case 'youtube': return <svg aria-hidden="true" viewBox="0 0 100 100"><rect x="2" y="16" width="96" height="68" rx="19" fill="#e00"/><path d="M41 34V66L68 50Z" fill="#fff"/></svg>;
    case 'nordvpn': return <svg aria-hidden="true" viewBox="0 0 100 100"><circle cx="50" cy="50" r="48" fill="#2653ee"/><path d="M9 70L34 33L42 44L54 23L91 70L63 46L68 63L53 49L41 63L39 50Z" fill="#fff"/></svg>;
    case 'capcut': return <svg className="sm-capcut" aria-hidden="true" viewBox="0 0 100 100"><path d="M93 12L10 68V79H90V68L10 29V21H88V28L10 68M10 29L94 88" stroke="#fff" strokeWidth="7" fill="none"/></svg>;
    case 'lovable': return <svg aria-hidden="true" viewBox="0 0 100 100"><defs><linearGradient id={'lov-' + uid} x2=".2" y2="1"><stop stopColor="#ff7626"/><stop offset=".5" stopColor="#fc3272"/><stop offset="1" stopColor="#5552ff"/></linearGradient></defs><path fill={'url(#lov-' + uid + ')'} d="M10 90V31A22 22 0 0 1 54 31V46A24 24 0 1 1 70 90Z"/></svg>;
    case 'netflix': return <svg aria-hidden="true" viewBox="0 0 100 100"><rect x="14" y="10" width="22" height="80" rx="4" fill="#b20710"/><rect x="64" y="10" width="22" height="80" rx="4" fill="#b20710"/><path d="M14 10H36L86 90H64Z" fill="#e50914"/></svg>;
    case 'chatgpt': return <svg viewBox="0 0 100 100" className="sm-chat" aria-hidden="true">
      <image href="/assets/pass-chat.webp" width="100" height="100" />
    </svg>;
    case 'canva': return <svg aria-hidden="true" viewBox="0 0 100 100"><circle cx="50" cy="50" r="46" fill="#00c4cc"/><path d="M64 36A18 18 0 1 0 64 64" fill="none" stroke="#fff" strokeWidth="10" strokeLinecap="round"/></svg>;
    default: return <Glyph kind={brand} />;
  }
}

export function ProductMark({ product, uid }) {
  if (product.logo_url) return <svg viewBox="0 0 100 100" aria-hidden="true"
    className={identity(product).brand === 'chatgpt' ? 'sm-chat' : undefined}>
    <image href={product.logo_url} width="100" height="100" preserveAspectRatio="xMidYMid meet" />
  </svg>;
  return <Mark brand={identity(product).brand} uid={uid} />;
}

const brands = { telegram:'Telegram', surfshark:'Surfshark', spotify:'Spotify', youtube:'YouTube', nordvpn:'NordVPN', capcut:'CapCut', lovable:'Lovable', chatgpt:'ChatGPT', netflix:'Netflix', canva:'Canva' };

export function passName(p) {
  const {brand} = identity(p);
  const label = brands[brand] || p.brand_name;
  const name = p.choices > 1 ? p.family : p.name.trim();
  if (p.choices > 1) return [name, p.choices + ' plans'];
  if (!label || !name.toLowerCase().startsWith(label.toLowerCase())) return [name, p.variant || ''];
  const tail = name.slice(label.length).trim();
  const plan = (p.term ? tail.replace(/\b\d+\s*(?:months?|weeks?|days?|years?|[mdwy])\b/i,'') : tail)
    .replace(/^[\s·•—–-]+|[\s·•—–-]+$/g,'').replace(/\s+/g,' ').replace(/^plus\b/i,'Plus').replace('1200 Credits','· 1,200 credits');
  return [label, plan || p.variant || ''];
}

// Keep full listing artwork in the plan details when a pass has its own icon.
export function hasPlanImage(p) {
  return Boolean(p.image_url && (p.logo_url || ['telegram','surfshark','spotify','youtube','chatgpt','nordvpn','capcut','lovable'].includes(identity(p).brand)));
}

export function PassFace({product:p, detail=false, index}) {
  const [name,plan] = passName(p);
  const price = money(p.price);
  return <span className="sm-paper">
    <span className="sm-scene" data-scene={identity(p).scene} aria-hidden="true" />
    <span className="sm-serial"><span>{p.group}</span><span>SM / {index == null ? p.id.slice(-4) : String(index+1).padStart(2,'0')}</span></span>
    <strong className="sm-title" data-long={name.length>12 || undefined}>{name}</strong>
    {p.image_url && !hasPlanImage(p) ? <img className="sm-photo" src={p.image_url} alt={p.image_alt || p.name} width={p.image_width} height={p.image_height} loading={detail?'eager':'lazy'} /> :
      <span className="sm-logo"><ProductMark product={p} uid={'face-'+p.id} /></span>}
    <span className="sm-plan">{plan}</span>
    <span className="sm-term">{[p.term, stockLabel(p)].filter(Boolean).join(' · ')}</span>
    <span className="sm-stub">
      <span data-long={price.length>8 || undefined}>{price} <small>USDT</small>
        {!!p.ngn && <small className="sm-est">≈ ₦{Math.round(p.ngn*p.price).toLocaleString('en-US')}</small>}</span>
      <span className="sm-bars" />
    </span>
    {detail && <span className="sm-reverse"><small>PASS DETAILS</small><strong>{name}</strong>
      <span>{p.description || p.name}</span><small>{[p.term,'Digital delivery'].filter(Boolean).join(' · ')}</small></span>}
  </span>;
}

export function Tile({ product:p, index }) {
  return <a className="sm-pass" href={p.public_path || path('/product',p.id)} draggable="false"
    aria-label={['View '+p.name,p.choices>1 && p.choices+' plans',money(p.price)+' USDT',stockLabel(p)].filter(Boolean).join(' · ')}
    data-skin={identity(p).brand} data-tint={p.card_colour} data-product-tile data-group={p.group}
    data-stock-label={stockLabel(p)} data-available={String(p.available)} data-search={[p.name,p.group,p.subgroup,p.term,p.family,p.variant].join(' ').toLowerCase()}>
    <PassFace product={p} index={index} />
  </a>;
}

export function PassRail({ products, label = 'Product links' }) {
  return <nav className="sm-rail" aria-label={label}>
    {products.map(p => {
      const name = p.choices > 1 ? p.family : p.name;
      const stock = stockLabel(p).replace(/ · 0$/, '');
      const estimated = p.delivery_minutes > 0 && !(p.available_count ?? p.stock);
      const state = p.available ? 'in-stock' : estimated ? 'estimated' : 'sold-out';
      return <a key={p.id} className="sm-pick" href={p.public_path || path('/product', p.id)}
        data-skin={identity(p).brand} data-tint={p.card_colour} aria-label={`View ${name} · ${money(p.price)} USDT · ${stock}`}>
        <span className="sm-pick-head">
          <span className="sm-pick-icon"><ProductMark product={p} uid={'rail-' + p.id} /></span>
          <span className="sm-pick-arrow"><Arrow direction="up" /></span>
        </span>
        <strong className="sm-pick-name">{name}</strong>
        <span className="sm-pick-meta">
          <span className="sm-pick-price">{money(p.price)} <small>USDT</small></span>
          <span className={`stock ${state}`}><i />{stock}</span>
        </span>
      </a>;
    })}
  </nav>;
}

export function PassGallery({products}) {
  return <section className="sm-gallery" aria-label="Product passes" data-gallery>
    <div className="sm-stage">
      {products.map((p,i)=><Tile key={p.id} product={p} index={i} />)}
    </div>
    <div className="sm-actions">
      <button type="button" data-move="-1" aria-label="Previous pass">←</button>
      <a className="sm-open" href={products[0].public_path || path('/product',products[0].id)}>View plan</a>
      <button type="button" data-move="1" aria-label="Next pass">→</button>
    </div>
    <div className="sm-status" role="status" />
    <PassRail products={products}/>
  </section>;
}

function term(product) {
  return [product.term, stockLabel(product)].filter(Boolean).join(' · ');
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
