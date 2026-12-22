import { Estimate,PlanTools,Suggestions } from './shopping';
import { Deck, hasPlanImage, PassFace, PassGallery, PassRail, passName, identity } from './showcase';
import { Action, Arrow, Breadcrumbs, Empty, Form, Glyph, Heading, Quantity, Submit, money, path, query, stockLabel } from './ui';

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

const paths = {
  heart:'M12 21L3 12C-2 4 7 0 12 6C17 0 26 4 21 12Z',
  time:'M21 12A9 9 0 1 1 3 12A9 9 0 1 1 21 12M12 7v5l4 2',
  shield:'M12 2L4 5v6q0 7 8 11 8-4 8-11V5ZM8 12l3 3 5-6',
  flip:'M3 11a9 9 0 0 1 16-5l2 3m0-6v6h-6M21 13a9 9 0 0 1-16 5l-2-3m0 6v-6h6',
};
function Icon({kind,filled}) {
  return <svg aria-hidden="true" width="19" height="19" viewBox="0 0 24 24" stroke="currentColor"
    fill={filled?'currentColor':'none'} strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d={paths[kind]}/></svg>;
}

export function Home({ context, products, featured, groups, homepage, maintenance, count, brands = [] }) {
  // Flask sends at most six home tiles, but groups describe the entire catalog.
  const partial = count > products.length;
  return <>
    <section className="home-intro hero-stage" data-hero-stage>
      <canvas className="hero-waves" data-hero-canvas aria-hidden="true" />
      <div className="wrap home-grid hero-grid">
        <div className="home-copy">
          <div className="kicker">{context.shop_name} · stockmarkky.com</div>
          <h1>{homepage.headline || <>Digital subscriptions<br className="desktop-break" /> and <span className="hero-accent">products.</span></>}</h1>
          <p>{homepage.intro || 'Compare AI tools, streaming plans, design software and VPNs worldwide.'}</p>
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
          <PassGallery products={products} />
          <a className="text-link sm-more" href={allProducts} data-home-more>Full catalogue <Arrow /></a>
          <p className="empty-filter" data-home-empty hidden>No matches. Try another category or search.</p>
        </> : <div className="empty"><h3>No products listed yet</h3><p>New listings will appear here when the shop adds them.</p></div>}
      </div>
    </section>
    <section className="wrap store-section">
      <h2>What does {context.shop_name} sell?</h2>
      <p>Stockmarkky.com is the online store for {context.shop_name}. Compare AI tools, streaming plans, VPNs and design software by price and duration. Each listing shows whether you can order today.</p>
      {brands.length > 0 && <nav className="shop-pills" aria-label="Browse plans by brand">
        {brands.map(brand => <a href={brand.path} key={brand.path}>{brand.name}</a>)}
      </nav>}
      <p>Prices are in USD at a fixed store rate of 1 USD = 1 USDT. After delivery, open Orders or the private link in your guest receipt.</p>
      <p><a className="text-link" href="/plan-finder">Find plans within my budget <Arrow /></a></p>
      {context.country === 'NG' && <p><a className="text-link" href="/nigeria">Compare subscription prices in Nigeria <Arrow /></a></p>}
      <p><a className="text-link" href="/blog">Read buying and activation guides <Arrow /></a></p>
      <a className="text-link" href="/about">About {context.shop_name} and digital delivery <Arrow /></a>
    </section>
  </>;
}

export function Catalogue({ subgroups = [], subgroup, groups, products, selected, query: search, sort, in_stock, sold_out, filtered, maintenance }) {
  const filters = { q: search, sort, stock: in_stock ? '1' : sold_out ? 'sold' : '' };
  return <div className="wrap page" data-catalogue>
    <form className="shop-controls" method="get" action={allProducts} role="search" data-catalogue-form>
      <input type="hidden" name="group" defaultValue={selected} />
      <input type="hidden" name="subgroup" defaultValue={subgroup} />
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
          <label className="sort-field"><span className="sr-only">Availability</span>
            <select name="stock" data-stock-picker defaultValue={filters.stock} aria-label="Availability">
              <option value="">All stock</option><option value="1">In stock</option><option value="sold">Sold out</option>
            </select></label>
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
      {subgroups.length > 0 && <nav className="shop-pills subcategories" aria-label={selected + ' subgroups'}>
        <span className="subgroup-title">Narrow down {selected}</span>
        {['', ...subgroups].map(name => <a key={name} data-subgroup={name}
          aria-current={(subgroup || '') === name ? 'true' : undefined}
          href={query(allProducts, {...filters, group: selected, subgroup: name})}>{name || 'All ' + selected}</a>)}
      </nav>}
      <div className="result-line">
        <p data-result-count>{products.length} {products.length === 1 ? 'product' : 'products'}{selected && ` in ${[selected, subgroup].filter(Boolean).join(' › ')}`}</p>
        {(filtered || sort) && <a className="text-link" data-clear-filters href={allProducts}>Clear filters</a>}
        {maintenance && <span className="shop-paused">Checkout is temporarily paused</span>}
      </div>
      {products.length > 0 ? <PassGallery products={products} /> :
        <Empty title={filtered ? 'Nothing matches your filters' : 'No products listed yet'} kind="general">
          {filtered && <><p>Try a different product name or browse all categories.</p><Action href={allProducts} data-clear-filters arrow={false}>Show all products</Action></>}
        </Empty>}
    </div>
    {groups.some(g => g.path) && <nav className="result-line" aria-label="Category pages">
      {groups.filter(g => g.path).map(g => <a key={g.path} className="text-link" href={g.path}>{g.name} <Arrow /></a>)}
    </nav>}
  </div>;
}

export function Product({ product, saved, waiting, variants, related, maintenance, context, guide_path, faq=[], reviews=[] }) {
  const questions = faq.length ? faq : [
    ...(product.term ? [['How long is this plan?', 'The listed duration is ' + product.term + '. Check the activation instructions for when it starts.']] : []),
    ['Where do I find my purchase?', 'Open Orders after signing in. For guest checkout, use the receipt sent to your checkout email.'],
    ['What should I check before paying?', 'Confirm the supported country, account type and device limits with support if the listing does not specify them.'],
  ];
  const categoryUrl = product.category_path || query(allProducts, { group: product.group });
  const [brand, plan] = passName(product);
  const subtitle = [plan, brand !== product.name && product.term].filter(Boolean).join(" · ");
  const {available,term,warranty,description,plan_details,safety_notice,eligibility} = product;
  const saveLabel = !context.account ? 'Sign in to save' : saved ? 'Remove from wishlist' : 'Save to wishlist';
  const heart = <Icon kind="heart" filled={saved} />;
  const long = description?.length > 210;
  const summary = long ? description.slice(0,200).replace(/\s+\S*$/, '')+'…' : description;
  const cost = amount => <div className="sm-price" aria-live="polite">
    <b data-order-total>{money(amount)}</b> <small>USD</small>
    <small> · <span data-settlement-total>{money(amount)}</span> USDT</small>
    <Estimate amount={amount} rate={product.ngn} /></div>;
  return <div className="wrap page">
    <Breadcrumbs links={[[ 'Shop', allProducts ], [product.group, categoryUrl], ...(product.subgroup ? [[product.subgroup, product.subgroup_path]] : [])]} current={product.name} />
    <div className="sm-detail" data-skin={identity(product).brand} data-tint={product.card_colour}>
      <div className="sm-display">
        <div className="sm-orbit" />
        <span className="sm-caption">DIGITAL PASS / {product.id.slice(-4).toUpperCase()}</span>
        <div className="sm-pass" aria-hidden="true"><PassFace product={product} detail /></div>
        <button type="button" className="sm-flip" aria-pressed="false" hidden><Icon kind="flip"/> Flip pass</button>
      </div>
      <section className="sm-copy">
        <div className="sm-spread">
          <span className="sm-stock" data-sold={!available || undefined}>{stockLabel(product)} · {product.group}</span>
          {context.account ? <Form csrf={context.csrf_token} action={path('/saved',product.id)}>
            {saved && <input type="hidden" name="remove" value="1"/>}
            <button className="sm-save" aria-label={saveLabel} title={saveLabel} aria-pressed={saved}>{heart}</button>
          </Form> : <a className="sm-save" href="/login" aria-label={saveLabel} title={saveLabel}>{heart}</a>}
        </div>
        <h1 aria-label={product.name} data-long={brand.length>12 || undefined}>{brand}{subtitle && <span> {subtitle}</span>}</h1>
        {summary && <p className="multiline">{summary}</p>}
        <div className="sm-facts">
          {term && <span><Icon kind="time"/>{term}</span>}
          {warranty && <span><Icon kind="shield"/>{warranty.replace(/^(\d+) (day|week|month|year)s?$/i,'$1-$2')}{!/warranty/i.test(warranty) && ' warranty'}</span>}
        </div>
        {!safety_notice && <p className="sm-fine">Fixed store rate · 1 USD = 1 USDT</p>}
        {maintenance || !available || safety_notice ? <>
          <div className="sm-bill">{cost(product.price*product.min)}</div>
          {product.min > 1 && <small className="sm-fine">{money(product.price)} USD each · Minimum quantity {product.min}</small>}
          {maintenance && paused}
          {safety_notice && <a href="/help#support-contact" className="button primary wide">Contact support <Arrow /></a>}
        </> : <Form action={path('/cart',product.id)} csrf={context.csrf_token} className="fields sm-buy" data-unit-price={product.price}>
          <div className="sm-bill sm-spread">
            {cost(product.price*product.min)}
            <Quantity id="product-quantity" product={product} value={product.min} stepper hideLabel />
          </div>
          <Submit wide name="action" value="checkout" data-order-pay>Continue to checkout</Submit>
          <Submit wide variant="secondary" name="action" value="add">Add to cart</Submit>
          <small className="sm-fine">{money(product.price)} USD each · Minimum quantity {product.min}</small>
        </Form>}
        {!available && <PlanTools product={product} context={context} waiting={waiting} variants={variants} />}
        {(long || plan_details || warranty || hasPlanImage(product)) && <details open={Boolean(eligibility || safety_notice)}>
          <summary>{eligibility?'Check eligibility before buying':safety_notice?'Account safety':'Plan details'}</summary>
          {hasPlanImage(product) && <img src={product.image_url} width={product.image_width} height={product.image_height}
            alt={product.image_alt || product.name} loading="lazy" decoding="async" />}
          {long && <p className="multiline">{description}</p>}
          {plan_details && <p className="multiline">{plan_details}</p>}
          {!plan_details && warranty && <p>Warranty · {warranty}</p>}
        </details>}
        {context.country === 'NG' && !product.seo_hidden && <details><summary>Buying {product.name} in Nigeria?</summary>
          <p>The minimum order costs {money(product.price * product.min)} USD{product.min > 1 ? ' for ' + product.min + ' units' : ''}.
            {product.ngn && <> That’s approximately ₦{Math.round(product.ngn * product.price * product.min).toLocaleString('en-US')} at the displayed rate.</>}
            {' '}Check account region and activation requirements before paying. Your checkout shows the final amount and payment options.</p>
          <a className="text-link" href={product.brand_path?.replace('/brand/', '/nigeria/') || '/nigeria'}>Compare prices in Nigeria</a>
        </details>}
        <details><summary>How do I get my purchase?</summary>
          <p>{product.delivery_minutes > 0
            ? `Estimated delivery within ${product.delivery_minutes} minutes of payment confirmation.`
            : 'Standard in-stock orders are delivered the same day payment is confirmed, including weekends.'}</p>
          <p>Delivery is online. There’s no parcel or shipping charge. After payment is confirmed and your order is fulfilled, open <a className="text-link" href="/orders">Orders</a> to see your delivery. For guest checkout, use the private link sent to your checkout email.</p>
        </details>
        <details><summary>What if I need a replacement or refund?</summary>
          <p>{context.country === "NG" && "In Nigeria, we don’t accept change-of-mind returns after digital delivery. "}We review faulty purchases separately. <a className="text-link" href="/about#returns">Read our return policy</a>.</p>
          <p>Check the warranty and terms on this plan before you pay. If your purchase doesn’t work, open the receipt and choose “Request a replacement” where available. For refund questions, <a className="text-link" href="/help#support-contact">contact support</a> with your order reference. Keep passwords and activation codes private.</p>
        </details>
        {available && <PlanTools product={product} context={context} waiting={waiting} variants={variants} />}
        <div className="button-row">
          {product.brand_path && <a className="text-link" href={product.brand_path}>Explore {product.brand_name} plans <Arrow /></a>}
          <a className="text-link" href="/help">Need help? <Arrow direction="up" /></a>
        </div>
      </section>
    </div>
    {related.length > 0 && <section className="store-section">
      <div className="section-heading"><h2>Explore more passes</h2><a className="text-link" href={categoryUrl}>View category <Arrow /></a></div>
      <PassRail products={related} label="Related product links" />
    </section>}
    <section className="store-section card">
      <h2>Questions about {product.name}</h2>
      {!safety_notice && !product.seo_hidden && <section className="store-section">
        <h3>Can I buy {product.name} from {context.shop_name}?</h3>
        <p>{maintenance ? 'Checkout is temporarily paused.' : !available ?
          'This plan is currently unavailable. Check this page for stock updates or sign in for a restock alert.' :
          <>Yes. {context.shop_name} lists {product.name} for {money(product.price)} USD per item.
            {product.min > 1 && <> The minimum order is {product.min} items ({money(product.min * product.price)} USD).</>}
            {product.delivery_minutes > 0 && <> Estimated delivery is {product.delivery_minutes} {product.delivery_minutes === 1 ? 'minute' : 'minutes'} after payment confirmation.</>}
            {' '}Check the account and region requirements before checkout.</>}</p>
      </section>}
      {questions.map(([question,answer],i)=><details className="store-section" key={i}>
        <summary><strong>{question}</strong></summary><p className="multiline">{answer}</p></details>)}
      <div className="button-row"><a className="text-link" href={guide_path || "/blog"}>{guide_path ? "Read this plan’s buying guide" : "Buying guides"} <Arrow /></a></div>
    </section>
    <section className="store-section card"><h2>Customer reviews</h2>
      {reviews.length ? reviews.map((r,i)=><article key={i} className="store-section">
        <strong>{r.rating} / 5 · Verified purchase</strong><p className="multiline">{r.text}</p></article>) :
        <p>No published reviews yet. After delivery, open your receipt to review this plan.</p>}
      {context.trust && <a className="text-link" href={context.trust} target="_blank" rel="noopener noreferrer">Read store reviews on Trustpilot ↗</a>}
    </section>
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
            <p>{product.delivery_minutes > 0 && <>Estimated delivery within {product.delivery_minutes} min · </>}{product.term && `${product.term} · `}{money(product.price)} USD each</p></div>
        </> : <><Glyph /><div><h2>Unavailable product</h2><p>This listing is no longer available.</p></div></>}</div>
        <Form className="cart-item-form" action={path('/cart', id)} csrf={context.csrf_token}>
          {product?.available && <><Quantity id={`cart-quantity-${index + 1}`} product={product} value={quantity} label={`Quantity for ${product.name}`} hideLabel />
            <button className="button secondary" name="action" value="update" type="submit">Update</button></>}
          <button className="text-link" name="action" value="remove" type="submit" formNoValidate>Remove</button>
        </Form>
        <div className="cart-item-action">{resume ? <Action href={path('/guest/orders', resume)} variant="primary">Resume payment</Action> : available ? <>
          <strong>{money(product.price * quantity)} <small>USD</small><small> · {money(product.price * quantity)} USDT</small><Estimate amount={product.price*quantity} rate={product.ngn}/></strong>
          {!maintenance && <Action href={query(path('/checkout', id), {quantity})} variant="primary">Checkout</Action>}
        </> : product?.available ? <span className="state attention">Update quantity</span> : <span className="state negative">Unavailable</span>}</div>
      </article>
    )}</div> : <Empty title="Your cart is empty" kind="general">
      <p>Save a product here when you’re ready to review it.</p><Action href={allProducts} variant="primary">Browse products</Action>
    </Empty>}
  </div>;
}

const topics = [
  ['store', 'What is Stockmarkky.com?', 'Stock Markky sells digital subscriptions. Your store wallet holds credit for purchases. If someone promises profits for sending money, contact the store before you pay.', '/about', 'Check store details'],
  ['profile', 'How do I change my profile photo or username?', 'Go to Account → Profile. Choose a JPG, PNG or WebP up to 5 MB, enter a unique username and select Save profile. You can also remove your photo here. Your sign-in email stays the same.', '/profile', 'Edit profile'],
  ['restock', 'Where is my restock email?', 'Check the inbox of the account you used when you requested the alert, including Spam and Promotions. Alerts apply to the exact plan you selected and do not reserve stock.', '/blog/where-restock-emails-go', 'Check your alert'],
  ['quantities', 'Why can’t I increase the quantity?', 'The + button stops at the current order limit for that plan. If you need more, contact support with the plan name and quantity before paying.', '/help#support-contact', 'Contact support'],
  ['paid-order', 'My order says paid. Where is my delivery?', 'Paid means your payment was confirmed. Open the order to check delivery progress. If the delivery estimate has passed, contact support with your order reference. Please don’t pay twice.', '/orders', 'Check orders'],
  ['email-wallet', 'Can I use Stock Markky without Telegram?', 'Yes. Sign up with your email, verify the code in your inbox, then choose Create my wallet on your dashboard. You can add funds, pay for products and open deliveries on the website.', '/signup', 'Create an account'],
  ['wallet-choice', 'Which wallet should I choose?', 'If you already use the bot, choose Connect my Telegram wallet to access your existing balance and orders. Otherwise, choose Create my wallet to start with 0 USDT. You can’t switch wallets after setup or combine their balances.', '/wallet', 'Open wallet'],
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

export function Help({ telegram_url, email_url, support_email }) {
  const hasSupport = Boolean(telegram_url || email_url);
  return <div className="wrap page">
    <Breadcrumbs links={[[ 'Home', '/' ]]} current="Help Centre" />
    <Heading title="Help Centre" id={hasSupport ? undefined : 'support-contact'}>Choose a wallet, track a payment or find your order.</Heading>
    <div className="detail-grid">
      <section className="faq-list" data-help-topics>
        <div className="help-search-field" data-help-controls hidden>
          <label htmlFor="help-search">Search help</label>
          <input id="help-search" className="help-search" type="search" placeholder="Try profile, restock alert or guest order" data-help-search />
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
        {email_url && <a className="button secondary" href={email_url} style={{ overflowWrap: "anywhere" }}>{support_email} <Arrow direction="up" /></a>}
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
