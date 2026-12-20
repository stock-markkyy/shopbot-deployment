import { Analytics } from './analytics';
import Head from 'next/head';
import Script from 'next/script';
import { Arrow, Form, Glyph, money } from './ui';

const paymentPages = ['checkout', 'pay', 'deposit', 'deposit_detail', 'guest_order'];

function Brand({ name }) {
  return <a className="brand" href="/">
    <span className="brand-mark" aria-hidden="true" /><span className="brand-wordmark" aria-hidden="true" />
    <span className="sr-only">{name}</span>
  </a>;
}

function AccountMenu({ account, wallet, csrf_token }) {
  return <details className="account-dropdown" data-account-menu>
    <summary className="account-pill account-trigger" aria-label="Account">
      <span className="account-avatar" aria-hidden="true">{account.photo ? <img src={account.photo} alt="" /> : (account.name || account.username || account.email)[0]?.toUpperCase()}</span>
      <span className="account-label">Account</span> <span className="account-caret" aria-hidden="true" />
    </summary>
    <div className="account-popover">
      {account.username && <strong className="menu-email">@{account.username}</strong>}
      <p className="menu-email">{account.email}</p>
      <nav aria-label="Account menu">
        <a href="/dashboard">Overview <Arrow /></a>
        <a href="/profile">Profile <Arrow /></a>
        <a href="/wallet">Wallet {wallet && <strong>{money(wallet.wallet_usdt)} USDT</strong>}<Arrow /></a>
        {wallet && <><a href="/deposit">Add funds <Arrow /></a><a href="/wallet#transactions">Transactions <Arrow /></a></>}
        <a href="/orders">Orders <Arrow /></a>
        <a href="/help">Support <Arrow /></a>
      </nav>
      <fieldset className="appearance-selector" data-theme-controls hidden>
        <legend>Appearance</legend>
        <div className="appearance-options">{[['light', 'Light'], ['dark', 'Dark'], ['system', 'Device']].map(([value, label]) =>
          <label key={value}><input type="radio" name="shop-theme" value={value} data-theme-preference /><span>{label}</span></label>
        )}</div>
      </fieldset>
      <Form action="/logout" csrf={csrf_token}><button type="submit">Sign out <Arrow /></button></Form>
    </div>
  </details>;
}

function Header({ context, guest }) {
  const { endpoint, account, wallet, cart_count = 0 } = context;
  return <header className="site-header">
    <div className="wrap header-inner">
      <Brand name={context.shop_name} />
      <nav className="site-nav" aria-label="Main navigation">
        <a href="/catalogue" aria-current={endpoint === 'catalogue' ? 'page' : undefined}>Shop</a>
        {guest ? <a href="/guest/orders" aria-current="page">Find order</a> : <>
          <a href="/wallet" aria-current={['wallet', 'deposit', 'deposit_detail'].includes(endpoint) ? 'page' : undefined}>Wallet</a>
          <a href="/orders" aria-current={['orders', 'order_detail'].includes(endpoint) ? 'page' : undefined}>Orders</a>
        </>}
        <a href="/saved">Saved</a>
        <a href="/help" aria-current={endpoint === 'help_center' ? 'page' : undefined}>Help</a>
      </nav>
      <div className="nav-actions">
        <a className="header-search" href="/catalogue#catalogue-search" aria-label="Search products"><span className="search-mark" aria-hidden="true" /></a>
        {!guest && <a className="header-cart" href="/cart" aria-label={`Cart (${cart_count} ${cart_count === 1 ? 'product' : 'products'})`}
          aria-current={endpoint === 'cart' ? 'page' : undefined}>
          <span className="cart-symbol" aria-hidden="true" />
          {cart_count > 0 && <span className="cart-count" aria-hidden="true">{cart_count}</span>}
        </a>}
        {(!account || guest) && <button className="theme-toggle" type="button" data-theme-toggle aria-label="Dark mode" aria-pressed="false" hidden>
          <span className="theme-moon" aria-hidden="true" /><span className="theme-sun" aria-hidden="true" />
        </button>}
        {!guest && (account ? <>
          {wallet && <a className="account-pill header-wallet" href="/wallet" aria-label={`Wallet balance ${money(wallet.wallet_usdt)} USDT`}>
            <svg className="wallet-symbol" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true"><path d="M19 8V4L5 6a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h16V8H3"/><path d="M21 12h-5a2 2 0 0 0 0 4h5"/></svg><strong>{money(wallet.wallet_usdt)}</strong><span>USDT</span>
          </a>}
          <AccountMenu {...context} />
        </> : <a className="button primary header-signin" href="/login">Sign in <Arrow direction="up" /></a>)}
      </div>
    </div>
  </header>;
}

function Support({ inFlow = false }) {
  return <a className={`button primary floating-support${inFlow ? ' support-in-flow' : ''}`}
    href="/help#support-contact" target="_blank" rel="noopener noreferrer" aria-label="Support (opens in a new tab)">
    <span className="support-bubble" aria-hidden="true" />Support
  </a>;
}

function Footer({ context, guest }) {
  return <footer className="site-footer"><div className="wrap footer-main">
    <div><Brand name={context.shop_name} /><p>Digital subscriptions and products.</p></div>
    <nav aria-label="Shop links"><h2>Shop</h2><a href="/catalogue">Browse products</a>
      {!guest && <><a href="/wallet">My wallet</a><a href="/orders">Order history</a></>}
      <a href="/plan-finder">Budget finder</a>{context.country === 'NG' && <a href="/nigeria">Nigeria price guide</a>}
      <a href="/compare">Compare plans</a><a href="/saved">Saved &amp; recent</a>
      <a href="/blog">Buying guides</a><a href="/guest/orders">{context.account ? "Find an order" : "Find guest order"}</a>
    </nav>
    <nav aria-label="Support links"><h2>Support</h2><a href="/sell">Supply Stock Markky</a><a href="/about">About {context.shop_name}</a><a href="/help">Help centre</a>
      {context.trust && <a href={context.trust} target="_blank" rel="noopener noreferrer">Reviews on Trustpilot ↗</a>}
      {context.community && <a href={context.community} target="_blank" rel="noopener noreferrer">Telegram community ↗</a>}
      {context.bot_url && <a href={context.bot_url} rel="noopener noreferrer">Telegram bot <Arrow direction="up" /></a>}
    </nav>
  </div></footer>;
}

export function Storefront({ context, screen, data, seo, nonce, verification }) {
  const guest = !context.account && ['guest_order', 'guest_lookup'].includes(context.endpoint);
  const payment = paymentPages.includes(context.endpoint) || data.account_order;
  const Screen = screen.Component;
  const main = <main id="main" data-screen={context.endpoint} className={screen.soft ? 'soft-page' : undefined}>
    {context.endpoint !== 'index' && <div className="page-tide" aria-hidden="true" />}
    {context.messages?.length > 0 && <div className="wrap notices" role="status">
      {context.messages.map((message, index) => <p className="notice" key={index}>{message}</p>)}
    </div>}
    {context.account && !context.country && context.endpoint!=='profile' && <div className="wrap notices"><a className="notice" href="/profile">Confirm your country in Profile →</a></div>}
    {context.country === 'NG' && context.reference_date && <div className="wrap notices"><p className="notice">Naira estimates only · {context.reference_date} · <a className="text-link" href="https://www.exchangerate-api.com" rel="noopener noreferrer">Rates By Exchange Rate API</a></p></div>}
    {context.country === 'NG' && context.ngn && <div className="wrap notices"><p className="notice">Naira amounts are estimates.</p></div>}
    <Screen {...data} context={context} />
  </main>;
  return <>
    <Head>
      <title>{seo?.title || screen.title(data) + ' · ' + context.shop_name}</title>
      {verification && <meta name="google-site-verification" content={verification} />}
      {(!seo || seo.hidden) && <meta name="robots" content="noindex, follow" />}
      {seo?.canonical && <link rel="canonical" href={seo.canonical} />}
      {seo?.description && <meta name="description" content={seo.description} />}
      <meta property="og:site_name" content={context.shop_name} />
      {seo?.canonical && <meta property="og:url" content={seo.canonical} />}
      {seo?.canonical && <meta property="og:type" content={data.article ? 'article' : 'website'} />}
      {seo?.canonical && <meta property="og:title" content={seo.title} />}
      {seo?.description && <meta property="og:description" content={seo.description} />}
      {seo?.image && <meta property="og:image" content={seo.image} />}
      {seo?.canonical && <meta name="twitter:card" content="summary" />}
      {seo?.json && !seo.hidden && <script nonce={nonce} type="application/ld+json" dangerouslySetInnerHTML={{ __html: seo.json }} />}
      {context.csrf_token && <meta name="shop-form" content={context.csrf_token} />}
      <meta name="theme-color" content="#ffffff" />
      <link rel="icon" type="image/svg+xml" href="/assets/cart-tab.svg" />
      <link rel="preload" href="/assets/shop-sans.woff" as="font" type="font/woff" crossOrigin="anonymous" />
      <link rel="stylesheet" href="/assets/shop.css?v=37" />
      <link rel="stylesheet" href="/assets/shopping.css?v=1" />
      <link rel="stylesheet" href="/assets/passes.css?v=3" />
    </Head>
    <a className="skip" href="#main">Skip to content</a>
    <Header context={context} guest={guest} />
    {main}
    {context.endpoint !== 'help_center' && <Support inFlow={payment} />}
    {context.ga && <Analytics id={context.ga} canonical={!seo?.hidden && seo?.canonical} nonce={nonce}
      purchase={data.purchase} product={context.endpoint==='product_by_slug' ? data.product : null} />}
    <nav className="shop-dock" aria-label="Mobile shortcuts">{[['/','Home'],['/catalogue','Shop'],['/saved','Saved'],['/compare','Compare'],[context.account?'/dashboard':'/login',context.account?'Account':'Sign in']].map(([href,label])=><a href={href} key={href}>{label}</a>)}</nav>
    <Footer context={context} guest={guest} />
    <p className="sr-only" aria-live="polite" id="shop-feedback" />
    <Script src="/assets/shop.js?v=18" strategy="afterInteractive" />
  </>;
}
