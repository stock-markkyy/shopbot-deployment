import { Estimate,PlanTools,Suggestions } from './shopping';
import { Deck, Diagonal, Tile, ProductMark, cardTint, identity } from './showcase';
import { Action, Arrow, Breadcrumbs, Empty, Form, Glyph, Heading, Quantity, Stock, Submit, Values, money, path, query } from './ui';

const paused = <p className="notice">Checkout is temporarily paused. You can still browse.</p>;
const allProducts = '/catalogue';

function Search({ home = false, value }) {
  const id = home ? 'home-search' : 'catalogue-search';
  return <>
    <span className="search-mark" aria-hidden="true" />
    <label className="sr-only" htmlFor={id}>Search products</label>
    <input id={id} data-home-search={home || undefined} type="search" maxLength={100} name="q" placeholder="Search products" defaultValue={value} />
    <Suggestions id={id} />
    <button type="submit" className="button primary">Search</button>
  </>;
}

function ProductArt({ product, featured = false }) {
  if (product.image_url) {
    return <img className={featured ? 'featured-upload' : 'product-visual listing-upload'}
      src={product.image_url} width={product.image_width} height={product.image_height} alt={product.image_alt}
      fetchPriority="high" />;
  }
  if (product.nord_art && !product.card_brand && !product.card_colour) {
    return <img className={featured ? undefined : 'product-visual'} src="/assets/shop-nordvpn.webp" width="1392" height="928"
      alt="Nord VPN 3M shown on a laptop screen" fetchPriority="high" />;
  }
  if (!featured) {
    const { brand, scene } = identity(product);
    return <div ref={cardTint(product)} className="detail-cover tile" data-brand={brand} aria-hidden="true">
      <div className="cover"><div className="cover-scene" data-scene={scene} />
        <div className="emblem"><ProductMark product={product} uid="detail" /></div>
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

export function Catalogue({ groups, products, selected, query: search, sort, in_stock, filtered, maintenance }) {
  const filters = { q: search, sort, stock: in_stock ? '1' : '' };
  return <div className="wrap page" data-catalogue>
    <form className="shop-controls" method="get" action={allProducts} role="search" data-catalogue-form>
      <input type="hidden" name="group" defaultValue={selected} />
      <div className="shop-head">
        <h1>Browse products</h1>
        <div className="search home-search"><Search value={search} /></div>
      </div>
      <div className="shop-options">
        {groups.length > 0 && <nav className="shop-pills" aria-label="Shop by category">
          {['', ...groups.map(group => group.name)].map(name =>
            <a key={name} data-category={name} href={query(allProducts, { ...filters, group: name })}
              aria-current={(selected || '') === name ? 'true' : undefined}>{name || 'All'}</a>)}
        </nav>}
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
      </div>
    </form>
    <div data-results aria-busy="false">
      <div className="result-line">
        <p data-result-count>{products.length} {products.length === 1 ? 'product' : 'products'}{selected && ` in ${selected}`}</p>
        {(filtered || sort) && <a className="text-link" data-clear-filters href={allProducts}>Clear filters</a>}
        {maintenance && <span className="shop-paused">Checkout is temporarily paused</span>}
      </div>
      {products.length > 0 ? <ProductGrid products={products} catalogue /> :
        <Empty title={filtered ? 'Nothing matches your filters' : 'No products listed yet'} kind="general">
          {filtered && <><p>Try a different product name or browse all categories.</p><Action href={allProducts} data-clear-filters arrow={false}>Show all products</Action></>}
        </Empty>}
    </div>
    {groups.some(g => g.path) && <nav className="result-line" aria-label="Category pages">
      {groups.filter(g => g.path).map(g => <a key={g.path} className="text-link" href={g.path}>{g.name} <Arrow /></a>)}
    </nav>}
  </div>;
}

export function Product({ product, saved, waiting, variants, related, maintenance, context, faq=[], reviews=[] }) {
  const questions = faq.length ? faq : [
    ...(product.term ? [['How long is this plan?', 'The listed duration is ' + product.term + '. Check the activation instructions for when it starts.']] : []),
    ['Where do I find my purchase?', 'Open Orders after signing in. For guest checkout, use the receipt sent to your checkout email.'],
    ['What should I check before paying?', 'Confirm the supported country, account type and device limits with support if the listing does not specify them.'],
  ];
  const categoryUrl = product.category_path || query(allProducts, { group: product.group });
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
        {product.plan_details && <><h3>Plan and activation</h3><p className="multiline">{product.plan_details}</p></>}
        {product.brand_path && <a className="text-link" href={product.brand_path}>Explore {product.brand_name} plans <Arrow /></a>}
        {product.warranty && <p>Warranty · {product.warranty}</p>}
        <Values entries={[
          product.term && ['Duration', product.term], ['Availability', <Stock available={product.available} />],
          product.available && ['Minimum quantity', product.min], ['Delivery', 'Digital delivery on your order page'],
        ]} />
      </section>
      <aside className="card sticky-panel">
        <h2>Plan price</h2><p className="large-price"><strong>{money(product.price)}</strong><small>USDT</small></p>
        <Estimate amount={product.price} rate={product.ngn} />
        <PlanTools product={product} context={context} saved={saved} waiting={waiting} variants={variants} />
        {maintenance || !product.available ? <p className="notice">{maintenance ? 'Checkout is paused for maintenance.' : 'This plan is currently sold out.'}</p> : <>
          <Form action={path('/cart', product.id)} csrf={context.csrf_token} className="fields cart-add">
            <Quantity id="product-quantity" product={product} value={product.min} />
            <Submit wide name="action" value="add">Add to cart</Submit>
            <Submit wide variant="secondary" name="action" value="checkout">Continue to checkout</Submit>
          </Form>
        </>}
        <a className="text-link" href="/help">Need help? <Arrow direction="up" /></a>
      </aside>
    </div>
    <section className="store-section card">
      <h2>Questions about {product.name}</h2>
      {questions.map(([question,answer],i)=><details className="store-section" key={i}>
        <summary><strong>{question}</strong></summary><p className="multiline">{answer}</p></details>)}
      <div className="button-row"><a className="text-link" href="/blog">Buying guides <Arrow /></a></div>
    </section>
    <section className="store-section card"><h2>Customer reviews</h2>
      {reviews.length ? reviews.map((r,i)=><article key={i} className="store-section">
        <strong>{r.rating} / 5 · Verified purchase</strong><p className="multiline">{r.text}</p></article>) :
        <p>No published reviews yet. After delivery, open your receipt to review this plan.</p>}
      {context.trust && <a className="text-link" href={context.trust} target="_blank" rel="noopener noreferrer">Read store reviews on Trustpilot ↗</a>}
    </section>
    {related.length > 0 && <section className="store-section">
      <div className="section-heading"><h2>Explore other plans</h2><a className="text-link" href={categoryUrl}>View category <Arrow /></a></div>
      <ProductGrid products={related} />
    </section>}
  </div>;
}

export function Cart({ cart_items, maintenance, context }) {
  return <div className="wrap page">
    <header className="overview-heading"><div><h1>Shopping cart</h1>{cart_items.length > 0 && <p>Review each product and check it out separately.</p>}</div>
      <Action href={allProducts}>Continue shopping</Action></header>
    {maintenance && <p className="notice">Checkout is temporarily paused.</p>}
    {cart_items.length ? <div className="cart-list">{cart_items.map(({ id, product, quantity, available, resume }, index) =>
      <article className="card cart-row" key={id}>
        <div className="cart-item">{product ? <>
          {product.image_url ? <img className="cart-image" src={product.image_url} width="58" height="50" alt="" loading="lazy" /> : <Glyph kind={product.kind} />}
          <div><h2><a href={product.public_path || path('/product', product.id)}>{product.name}</a></h2>
            <p>{product.term && `${product.term} · `}{money(product.price)} USDT each</p></div>
        </> : <><Glyph /><div><h2>Unavailable product</h2><p>This listing is no longer available.</p></div></>}</div>
        <Form className="cart-item-form" action={path('/cart', id)} csrf={context.csrf_token}>
          {product?.available && <><Quantity id={`cart-quantity-${index + 1}`} product={product} value={quantity} label={`Quantity for ${product.name}`} hideLabel />
            <button className="button secondary" name="action" value="update" type="submit">Update</button></>}
          <button className="text-link" name="action" value="remove" type="submit" formNoValidate>Remove</button>
        </Form>
        <div className="cart-item-action">{resume ? <Action href={path('/guest/orders', resume)} variant="primary">Resume payment</Action> : available ? <>
          <strong>{money(product.price * quantity)} <small>USDT</small><Estimate amount={product.price*quantity} rate={product.ngn}/></strong>
          {!maintenance && <Action href={query(path('/checkout', id), {quantity})} variant="primary">Checkout</Action>}
        </> : product?.available ? <span className="state attention">Update quantity</span> : <span className="state negative">Unavailable</span>}</div>
      </article>
    )}</div> : <Empty title="Your cart is empty" kind="general">
      <p>Save a product here when you’re ready to review it.</p><Action href={allProducts} variant="primary">Browse products</Action>
    </Empty>}
  </div>;
}

const topics = [
  ['email-wallet', 'Can I use Stock Markky without Telegram?', 'Yes. Sign up with your email, verify the code in your inbox, then choose Use email wallet on your dashboard. You can add funds, pay for products and open deliveries on the website.', '/signup', 'Create an account'],
  ['wallet-choice', 'Which wallet should I choose?', 'If you already use the bot, choose Link Telegram wallet to access your existing balance and orders. Otherwise, choose Use email wallet to start with 0 USDT. You can’t switch wallets after setup or combine their balances.', '/wallet', 'Open wallet'],
  ['wallet', 'How do I add funds to my balance?', 'Open Wallet, select Add funds, choose a payment method and enter the amount in USDT. Follow the instructions on the deposit page. For a crypto transfer, check the network, address and exact amount before sending.', '/wallet', 'Open wallet'],
  ['deposit', 'I paid but my deposit is still pending. What should I do?', 'Open Website deposits and select the deposit. For a crypto transfer, submit the transaction hash. For a manual payment, submit the transaction reference from your receipt. If it’s under review, wait for confirmation. Don’t send a second payment.', '/wallet#website-deposits', 'Check website deposits'],
  ['expired-deposit', 'My deposit expired or was rejected. What now?', 'If you already sent funds, contact support with your deposit reference and payment details before trying again. If you haven’t paid, start a new deposit and follow the new instructions.', '/wallet#website-deposits', 'Find deposit reference'],
  ['transactions', 'Where can I see my balance and transaction history?', 'Your available balance appears at the top of Wallet. Scroll to USDT wallet transactions to review credits, purchases and refunds. For a missing payment, check Website deposits too.', '/wallet#transactions', 'View transactions'],
  ['checkout', 'Should I pay by wallet or direct payment?', 'Wallet uses your available shop balance. Direct payment, when offered, pays for one order and does not top up your wallet. Enter an email you can access to receive the private order link.', '/cart', 'Open cart'],
  ['orders', 'Where are my delivered items?', 'For a wallet purchase, sign in with the account you used, open Orders and select the order. Your items appear under Delivery once the order is fulfilled. For direct payment, use the private link in your email.', '/orders', 'View orders'],
  ['guest-orders', 'How do I find a guest order?', 'Open the private link sent to your checkout email. If you lost the link, enter your order reference on the guest order page and verify the code sent to that email.', '/guest/orders', 'Find a guest order'],
  ['signin', 'I didn’t receive my sign-in code. What should I do?', 'Check the email address you entered and look in your spam or junk folder. If the code expired, request a new one. Never share your code with anyone.', '/login/code', 'Sign in with a code'],
  ['password', 'How do I set or reset my password?', 'Enter your account email on the reset page. Verify the code from your inbox, then choose a new password.', '/password/reset', 'Reset password'],
];

export function Help({ telegram_url, email_url }) {
  const hasSupport = Boolean(telegram_url || email_url);
  return <div className="wrap page">
    <Breadcrumbs links={[[ 'Home', '/' ]]} current="Help Centre" />
    <Heading title="Help Centre" id={hasSupport ? undefined : 'support-contact'}>Choose a wallet, track a payment or find your order.</Heading>
    <div className="detail-grid">
      <section className="faq-list" data-help-topics>
        <div className="help-search-field" data-help-controls hidden>
          <label htmlFor="help-search">Search help</label>
          <input id="help-search" className="help-search" type="search" placeholder="Try email wallet, pending deposit or guest order" data-help-search />
        </div>
        <p className="notice" data-help-empty hidden role="status">No matching answers. Try another word or contact support.</p>
        {topics.map(([id, question, answer, href, label]) => <details className="card" id={id} key={id}>
          <summary>{question}</summary><p>{answer}</p><a className="text-link" href={href}>{label} <Arrow /></a>
        </details>)}
      </section>
      {hasSupport && <aside className="card sticky-panel support-links" id="support-contact" aria-label="Contact the shop">
        <h2>Contact support</h2>
        <p>Tell us what happened and include your order or deposit reference if you have one.</p>
        <p>Keep passwords, verification codes and private order links to yourself.</p>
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
