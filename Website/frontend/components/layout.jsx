import Head from 'next/head';
import Script from 'next/script';
import { Arrow, Form, Glyph, money } from './ui';

const accountPages = ['dashboard', 'wallet', 'deposit', 'deposit_detail', 'orders', 'order_detail', 'profile', 'help_center'];
const paymentPages = ['checkout', 'pay', 'deposit', 'deposit_detail', 'guest_order'];

function Brand({ name }) {
  return <a className="brand" href="/">
    <span className="brand-mark" aria-hidden="true" /><span className="brand-wordmark" aria-hidden="true" />
    <span className="sr-only">{name}</span>
  </a>;
}

function AccountMenu({ account, csrf_token }) {
  return <details className="account-dropdown" data-account-menu>
    <summary className="account-pill account-trigger">
      <span className="account-avatar" aria-hidden="true">{(account.name || account.email)[0]?.toUpperCase()}</span>
      Account <span className="account-caret" aria-hidden="true" />
    </summary>
    <div className="account-popover">
      <p className="menu-email">{account.email}</p>
      <nav aria-label="Account menu"><a href="/dashboard">Overview <Arrow /></a><a href="/profile">Profile <Arrow /></a></nav>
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

function Header({ context, guest, accountSection }) {
  const { endpoint, account, wallet, cart_count = 0 } = context;
  return <header className={`site-header${accountSection ? ' account-header' : ''}`}>
    <div className="wrap header-inner">
      <Brand name={context.shop_name} />
      {!accountSection && <nav className="site-nav" aria-label="Main navigation">
        <a href="/catalogue" aria-current={['index', 'catalogue', 'product_detail', 'checkout'].includes(endpoint) ? 'page' : undefined}>Shop</a>
        {guest ? <a href="/guest/orders" aria-current="page">Find order</a> : <>
          <a href="/wallet" aria-current={['wallet', 'deposit', 'deposit_detail'].includes(endpoint) ? 'page' : undefined}>Wallet</a>
          <a href="/orders" aria-current={endpoint === 'orders' ? 'page' : undefined}>Orders</a>
        </>}
        <a href="/help" aria-current={endpoint === 'help_center' ? 'page' : undefined}>Help</a>
      </nav>}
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
            <span className="balance-dot" aria-hidden="true" /><strong>{money(wallet.wallet_usdt)}</strong><span>USDT</span>
          </a>}
          <AccountMenu {...context} />
        </> : <a className="button primary header-signin" href="/login">Sign in <Arrow direction="up" /></a>)}
      </div>
    </div>
  </header>;
}

function AccountNav({ context }) {
  const { endpoint, wallet } = context;
  return <nav className="account-side-links" aria-label="Account navigation">
    <a className="account-side-link" href="/dashboard" aria-current={endpoint === 'dashboard' ? 'page' : undefined}><Glyph kind="productivity" /><span>Overview</span></a>
    <a className="account-side-link" href="/catalogue"><Glyph /><span>Browse products</span></a>
    <details className="account-wallet-links" open>
      <summary className={`account-side-link${['wallet', 'deposit', 'deposit_detail'].includes(endpoint) ? ' account-side-active' : ''}`}>
        <Glyph kind="wallet" /><span>Wallet</span><span className="account-caret" aria-hidden="true" />
      </summary>
      <div className="account-side-children">
        <a href="/wallet" aria-current={['wallet', 'deposit_detail'].includes(endpoint) ? 'page' : undefined}>Balance &amp; activity</a>
        {wallet && <><a href="/deposit" aria-current={endpoint === 'deposit' ? 'page' : undefined}>Add funds</a><a href="/wallet#transactions">Transactions</a></>}
      </div>
    </details>
    <a className="account-side-link" href="/orders" aria-current={['orders', 'order_detail'].includes(endpoint) ? 'page' : undefined}><Glyph kind="orders" /><span>Orders</span></a>
    <a className="account-side-link" href="/profile" aria-current={endpoint === 'profile' ? 'page' : undefined}><Glyph kind="productivity" /><span>Profile</span></a>
    <a className="account-side-link account-side-help" href="/help" aria-current={endpoint === 'help_center' ? 'page' : undefined}>
      <span className="account-side-glyph" aria-hidden="true">?</span><span>Support</span>
    </a>
  </nav>;
}

function AccountSidebar({ context }) {
  return <>
    <div className="account-mobile-bar"><button className="button secondary account-drawer-trigger" type="button"
      data-account-drawer-open aria-haspopup="dialog" aria-controls="account-drawer" aria-expanded="false" hidden>
      <span className="account-drawer-icon" aria-hidden="true" /> Account menu
    </button></div>
    <aside className="account-sidebar" aria-label="Account sidebar"><div className="account-sidebar-inner"><AccountNav context={context} /></div></aside>
    <dialog id="account-drawer" className="account-drawer" aria-labelledby="account-drawer-heading">
      <div className="account-drawer-inner"><div className="account-drawer-head"><h2 id="account-drawer-heading">Account menu</h2>
        <button className="button secondary" type="button" data-account-drawer-close autoFocus>Close</button>
      </div><AccountNav context={context} /></div>
    </dialog>
  </>;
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
      <a href="/guest/orders">Find guest order</a>
    </nav>
    <nav aria-label="Support links"><h2>Support</h2><a href="/help">Help centre</a>
      {context.bot_url && <a href={context.bot_url} rel="noopener noreferrer">Telegram bot <Arrow direction="up" /></a>}
    </nav>
  </div></footer>;
}

export function Storefront({ context, screen, data }) {
  const guest = ['guest_order', 'guest_lookup'].includes(context.endpoint);
  const accountSection = Boolean(context.account) && accountPages.includes(context.endpoint);
  const payment = paymentPages.includes(context.endpoint);
  const Screen = screen.Component;
  const main = <main id="main" data-screen={context.endpoint} className={screen.soft ? 'soft-page' : undefined}>
    {context.endpoint !== 'index' && <div className="page-tide" aria-hidden="true" />}
    {context.messages?.length > 0 && <div className="wrap notices" role="status">
      {context.messages.map((message, index) => <p className="notice" key={index}>{message}</p>)}
    </div>}
    <Screen {...data} context={context} />
  </main>;
  return <>
    <Head>
      <title>{screen.title(data)} · {context.shop_name}</title>
      <meta name="theme-color" content="#ffffff" />
      <link rel="icon" sizes="16x16 32x32 48x48" href="/assets/stock-markkyy-store-tab.ico" />
      <link rel="stylesheet" href="/assets/shop.css?v=32" />
    </Head>
    <a className="skip" href="#main">Skip to content</a>
    <Header context={context} guest={guest} accountSection={accountSection} />
    {accountSection ? <div className="account-layout" data-account-layout><AccountSidebar context={context} />{main}</div> : main}
    {payment && <Support inFlow />}
    <Footer context={context} guest={guest} />
    {!payment && context.endpoint !== 'help_center' && <Support />}
    <p className="sr-only" aria-live="polite" id="shop-feedback" />
    <Script src="/assets/shop.js?v=9" strategy="afterInteractive" />
  </>;
}
