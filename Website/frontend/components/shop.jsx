import { Deck, Diagonal, Tile, Mark, identity } from './showcase';
import { Action, Arrow, Breadcrumbs, Categories, Empty, Form, Glyph, Heading, Quantity, Stock, Submit, Values, money, path, query } from './ui';

const paused = <p className="notice">Checkout is temporarily paused. You can still browse.</p>;
const allProducts = '/catalogue';

function Search({ home = false, value }) {
  const id = home ? 'home-search' : 'catalogue-search';
  return <>
    <span className="search-mark" aria-hidden="true" />
    <label className="sr-only" htmlFor={id}>Search products</label>
    <input id={id} data-home-search={home || undefined} type="search" maxLength={100} name="q" placeholder="Search products" defaultValue={value} />
    <button type="submit" className={`button ${home ? 'primary' : 'secondary'}`}>Search</button>
  </>;
}

function ProductArt({ product, featured = false }) {
  if (product.image_url) {
    return <img className={featured ? 'featured-upload' : 'product-visual listing-upload'}
      src={product.image_url} width={product.image_width} height={product.image_height} alt={product.image_alt}
      fetchPriority={featured ? 'high' : undefined} />;
  }
  if (product.nord_art) {
    return <img className={featured ? undefined : 'product-visual'} src="/assets/shop-nordvpn.webp" width="1392" height="928"
      alt="Nord VPN 3M shown on a laptop screen" fetchPriority={featured ? 'high' : undefined} />;
  }
  if (!featured) {
    const { brand, scene } = identity(product);
    return <div className="detail-cover tile" data-brand={brand} aria-hidden="true">
      <div className="cover"><div className="cover-scene" data-scene={scene} />
        <div className="emblem"><Mark brand={brand} uid="detail" /></div>
      </div>
    </div>;
  }
  return <><div className="feature-symbol"><Glyph kind={product.kind} /></div><div className="feature-art-title">{product.name}</div></>;
}

function ProductGrid({ products, catalogue = false }) {
  return <div className={`product-grid${catalogue ? ' catalogue-products' : ''}`}>
    {products.map(product => <Tile key={product.id} product={product} />)}
  </div>;
}

export function Home({ products, featured, groups, homepage, maintenance, count }) {
  // Flask sends at most six home tiles, but groups describe the entire catalog.
  const partial = count > products.length;
  return <>
    <section className="home-intro hero-stage" data-hero-stage>
      <canvas className="hero-waves" data-hero-canvas aria-hidden="true" />
      <div className="wrap home-grid hero-grid">
        <div className="home-copy">
          <div className="kicker">Reliable • Fast • Safe</div>
          <h1>{homepage.headline || <>Digital subscriptions<br className="desktop-break" /> and <span className="hero-accent">products.</span></>}</h1>
          <p>{homepage.intro || 'Find a product, see the price upfront, and get your delivery in Orders.'}</p>
          <div className="hero-actions">
            <a className="button primary hero-cta" href="#catalogue">Explore products ↓</a>
            <a className="text-link" href={allProducts}>Browse all products <Arrow /></a>
          </div>
        </div>
        <Deck featured={featured} products={products} />
      </div>
    </section>
    <section className="shop-showcase" id="catalogue" aria-labelledby="home-products" data-home-shop={!partial || undefined}>
      <div className="wrap">
        <div className="shop-head">
          <h2 id="home-products">Browse products</h2>
          <form className="search home-search" action={allProducts} method="get" role="search"><Search home /></form>
        </div>
        {maintenance && paused}
        {groups.length > 0 && partial && <form className="filters" action={allProducts} method="get" aria-label="Browse products by category">
          <button type="submit" className="active">All</button>
          {groups.map(({ name }) => <button type="submit" key={name} name="group" value={name}>{name}</button>)}
        </form>}
        {groups.length > 0 && !partial && <div className="filters" role="group" aria-label="Filter products by category" data-home-filters>
          <button type="button" className="active" aria-pressed="true" data-filter="All">All</button>
          {groups.map(({ name }) => <button type="button" key={name} aria-pressed="false" data-filter={name}>{name}</button>)}
        </div>}
        {products.length ? <>
          <div className="bento-grid" data-home-grid>
            {products.map(p => <Tile key={p.id} product={p} />)}
            <a className="more" href={allProducts} data-home-more><Diagonal /><span>Full catalogue</span></a>
          </div>
          <p className="empty-filter" data-home-empty hidden>No matches. Try another category or search.</p>
        </> : <div className="empty"><h3>No products listed yet</h3><p>New listings will appear here when the shop adds them.</p></div>}
      </div>
    </section>
  </>;
}

export function Catalogue({ groups, count, products, selected, query: search, sort, in_stock, filtered, maintenance }) {
  const filters = { q: search, sort, stock: in_stock ? '1' : '' };
  return <div className="wrap page" data-catalogue>
    <Breadcrumbs links={[[ 'Home', '/' ]]} current="Shop" />
    <Heading title="Shop products">Prices are shown in USDT. Open a product to see its plan and details.</Heading>
    {groups.length > 0 && <section className="catalogue-categories" aria-labelledby="shop-categories">
      <div className="section-heading"><h2 id="shop-categories">Shop by category</h2></div>
      <nav className="category-grid" aria-labelledby="shop-categories">
        <Categories groups={[{ name: '', count, kind: 'general' }, ...groups]} filters={filters} selected={selected} />
      </nav>
    </section>}
    <div className="filter-panel">
      <form className="catalogue-form" method="get" action={allProducts} role="search" data-catalogue-form>
        <input type="hidden" name="group" defaultValue={selected} />
        <div className="search"><Search value={search} /></div>
        <div className="filter-tools">
          <label className="stock-filter"><input className="sr-only" type="checkbox" role="switch" name="stock" value="1" data-stock-picker defaultChecked={in_stock} />
            <span className="stock-filter-track" aria-hidden="true" /><span>In stock only</span></label>
          <label className="sort-field">Sort by
            <select name="sort" data-sort-picker aria-label="Sort products" defaultValue={sort}>
              {[['', 'Featured'], ['price-asc', 'Price: low to high'], ['price-desc', 'Price: high to low'], ['name', 'Name: A to Z']].map(([key, title]) =>
                <option key={key} value={key}>{title}</option>)}
            </select>
          </label>
        </div>
      </form>
    </div>
    <div data-results aria-busy="false">
      <div className="result-line"><p data-result-count>{products.length} {products.length === 1 ? 'product' : 'products'}{selected && ` in ${selected}`}</p>
        {(filtered || sort) && <a className="text-link" data-clear-filters href={allProducts}>Clear filters</a>}</div>
      {maintenance && paused}
      {products.length > 0 ? <ProductGrid products={products} catalogue /> :
        <Empty title={filtered ? 'Nothing matches your filters' : 'No products listed yet'} kind="general">
          {filtered && <><p>Try a different product name or browse all categories.</p><Action href={allProducts} data-clear-filters arrow={false}>Show all products</Action></>}
        </Empty>}
    </div>
  </div>;
}

export function Product({ product, related, maintenance, context }) {
  const categoryUrl = query(allProducts, { group: product.group });
  return <div className="wrap page">
    <Breadcrumbs links={[[ 'Shop', allProducts ], [product.group, categoryUrl]]} current={product.name} />
    <header className="product-heading"><Glyph kind={product.kind} size="large" />
      <div><h1>{product.name}</h1><p>{product.group}{product.term && <span> · {product.term}</span>}</p></div>
    </header>
    <div className="detail-grid">
      <section className="card product-info" aria-labelledby="product-details">
        <ProductArt product={product} />
        <h2 id="product-details">Product details</h2>
        {product.description && <p className="multiline">{product.description}</p>}
        <Values entries={[
          product.term && ['Duration', product.term], ['Availability', <Stock available={product.available} />],
          product.available && ['Minimum quantity', product.min], ['Delivery', 'Digital delivery on your order page'],
        ]} />
      </section>
      <aside className="card sticky-panel">
        <h2>Plan price</h2><p className="large-price"><strong>{money(product.price)}</strong><small>USDT</small></p>
        {maintenance || !product.available ? <p className="notice">{maintenance ? 'Checkout is paused for maintenance.' : 'This plan is currently sold out.'}</p> : <>
          <Form action={path('/cart', product.id)} csrf={context.csrf_token} className="fields cart-add">
            <input type="hidden" name="action" value="add" /><Quantity id="product-quantity" product={product} value={product.min} />
            <Submit wide>Add to cart</Submit>
          </Form>
          <Action href={path('/checkout', product.id)} wide>Continue to checkout</Action>
        </>}
        <a className="text-link" href="/help">Need help? <Arrow direction="up" /></a>
      </aside>
    </div>
    {related.length > 0 && <section className="store-section">
      <div className="section-heading"><h2>More in {product.group}</h2><a className="text-link" href={categoryUrl}>View category <Arrow /></a></div>
      <ProductGrid products={related} />
    </section>}
  </div>;
}

export function Cart({ cart_items, maintenance, context }) {
  return <div className="wrap page">
    <header className="overview-heading"><div><h1>Shopping cart</h1>{cart_items.length > 0 && <p>Review each product and check it out separately.</p>}</div>
      <Action href={allProducts}>Continue shopping</Action></header>
    {maintenance && <p className="notice">Checkout is temporarily paused.</p>}
    {cart_items.length ? <div className="cart-list">{cart_items.map(({ id, product, quantity, available }, index) =>
      <article className="card cart-row" key={id}>
        <div className="cart-item">{product ? <>
          {product.image_url ? <img className="cart-image" src={product.image_url} width="58" height="50" alt="" loading="lazy" /> : <Glyph kind={product.kind} />}
          <div><h2><a href={path('/product', product.id)}>{product.name}</a></h2>
            <p>{product.term && `${product.term} · `}{money(product.price)} USDT each</p></div>
        </> : <><Glyph /><div><h2>Unavailable product</h2><p>This listing is no longer available.</p></div></>}</div>
        <Form className="cart-item-form" action={path('/cart', id)} csrf={context.csrf_token}>
          {product?.available && <><Quantity id={`cart-quantity-${index + 1}`} product={product} value={quantity} label={`Quantity for ${product.name}`} hideLabel />
            <button className="button secondary" name="action" value="update" type="submit">Update</button></>}
          <button className="text-link" name="action" value="remove" type="submit" formNoValidate>Remove</button>
        </Form>
        <div className="cart-item-action">{available ? <>
          <strong>{money(product.price * quantity)} <small>USDT</small></strong>
          {!maintenance && <Action href={path('/checkout', id)} variant="primary">Checkout</Action>}
        </> : product?.available ? <span className="state attention">Update quantity</span> : <span className="state negative">Unavailable</span>}</div>
      </article>
    )}</div> : <Empty title="Your cart is empty" kind="general">
      <p>Save a product here when you’re ready to review it.</p><Action href={allProducts} variant="primary">Browse products</Action>
    </Empty>}
  </div>;
}

const topics = [
  ['checkout', 'What payment methods can I use at checkout?', 'Choose wallet payment if your linked Telegram wallet has enough funds. Direct payment shows the payment methods configured for your order and sends a private order link to your email.', '/cart', 'Open cart'],
  ['signin', 'I didn’t receive a sign-in code', 'Check your spam folder and confirm the email address. If the code expired, request another one from the email code page.', '/login/code', 'Sign in with a code'],
  ['password', 'How do I set or reset my password?', 'Enter your account email on the reset page. Verify the code from your inbox, then choose a password.', '/password/reset', 'Reset password'],
  ['wallet', 'How do I add funds?', 'Link your existing Telegram shop wallet, then choose Wallet → Add funds. Available methods and their instructions appear before you transfer.', '/wallet', 'Open Wallet'],
  ['guest-orders', 'How do I find a guest order?', 'Open the link in your order email, or enter your order reference. A one-time email code lets you reopen the receipt on a different device.', '/guest/orders', 'Find guest order'],
  ['deposit', 'Where can I check a deposit?', 'Open Website deposits from your wallet to view the transfer details and status. Use the transaction hash for an on-chain USDT transfer. Other methods may require a shop review.', '/wallet', 'Open Wallet'],
  ['orders', 'Where are my delivered items?', 'Open Orders, select your order, and look under Delivery. Keep the order reference if you need to contact the shop.', '/orders', 'View Orders'],
];

export function Help({ telegram_url, email_url }) {
  const hasSupport = Boolean(telegram_url || email_url);
  return <div className="wrap page">
    <Breadcrumbs links={[[ 'Home', '/' ]]} current="Help Centre" />
    <Heading title="Help Centre" id={hasSupport ? undefined : 'support-contact'}>Find help signing in, topping up your wallet, or opening a delivery.</Heading>
    <div className="detail-grid">
      <section className="faq-list" data-help-topics>
        <div className="help-search-field" data-help-controls hidden>
          <label htmlFor="help-search">Search help</label>
          <input id="help-search" className="help-search" type="search" placeholder="Try payment, password, or delivery" data-help-search />
        </div>
        <p className="notice" data-help-empty hidden role="status">No matching answers. Try another word or contact support.</p>
        {topics.map(([id, question, answer, href, label]) => <details className="card" id={id} key={id}>
          <summary>{question}</summary><p>{answer}</p><a className="text-link" href={href}>{label} <Arrow /></a>
        </details>)}
      </section>
      {hasSupport && <aside className="card sticky-panel support-links" id="support-contact" aria-label="Contact the shop">
        <h2>Contact support</h2>
        {telegram_url && <a className="button secondary" href={telegram_url} rel="noopener noreferrer">Telegram <Arrow direction="up" /></a>}
        {email_url && <a className="button secondary" href={email_url}>Email <Arrow direction="up" /></a>}
      </aside>}
    </div>
  </div>;
}

const errors = {
  403: ['Access unavailable', 'Sign in with the account that owns this order or wallet.'],
  404: ['Page not found', 'The product or page you’re looking for may have moved.'],
  405: ['This action is unavailable', 'Open the original page and try again.'],
  503: ['Temporarily unavailable', 'The shop couldn’t complete this request right now. Please try again shortly.'],
};

export const errorTitle = ({ code }) => (errors[code] || errors[503])[0];
export function ErrorPage({ code }) {
  const [title, detail] = errors[code] || errors[503];
  return <div className="wrap page compact-page"><section className="card recovery-card">
    <Glyph size="large" /><h1>{title}</h1><p>{detail}</p><div className="button-row">
      <Action href="/catalogue" variant="primary">Browse the shop</Action><Action href="/help" arrow={false}>Help Centre</Action>
    </div>
  </section></div>;
}
