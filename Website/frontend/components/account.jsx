import { Country } from './shopping';
import { Action, Arrow, DepositRows, Empty, Form, Glyph, Heading, OrderRows, Submit, Values, money, path } from './ui';

function ConnectWallet({ context, ready, overview = false, checkout }) {
  return <section className={overview ? 'card overview-connect' : 'card wallet-connection'} aria-labelledby="wallet-title">
    <Glyph kind="wallet" size={overview ? '' : 'large'} />
    {context.account.linked || context.account.email_wallet ? <>
      <h2 id="wallet-title">Wallet unavailable</h2>
      <p>Contact support for help with your existing wallet.</p>
      <Action href="/help">Get help</Action>
    </> : <>
      <h2 id="wallet-title">Set up your wallet</h2>
      <p>New here? Create a wallet with your email. You’ll start with 0 USDT and can add funds whenever you’re ready.</p>
      <p>{ready && !context.account.activating ? 'Already use our Telegram bot? Connect it to keep your balance and orders.' : 'A new wallet won’t include your Telegram balance.'} You can’t switch wallets after setup.</p>
      <div className="button-row">
        <Form action="/wallet/email" csrf={context.csrf_token}><Submit>{context.account.activating ? 'Finish setup' : 'Create my wallet'}</Submit></Form>
        {ready && !context.account.activating && <Form action="/wallet/link" csrf={context.csrf_token}>
          <button type="submit" className="button secondary">Connect my Telegram wallet</button>
        </Form>}
      </div>
    </>}
    {checkout && <a className="text-link overview-return" href={path('/checkout', checkout)}>Return to checkout <Arrow /></a>}
  </section>;
}

function Balance({ linked, wallet, checkout, overview = false }) {
  return <section className={`balance-card${overview ? ' overview-balance' : ''}`} aria-labelledby="balance-title">
    <div className={overview ? 'overview-balance-copy' : undefined}>
      {overview ? <div className="overview-balance-top"><Glyph kind="wallet" /><h2 id="balance-title">Available balance</h2></div>
        : <span id="balance-title">Available balance</span>}
      <p className="balance"><strong>{money(wallet.wallet_usdt)}</strong><small>USDT</small></p>
      <p>{linked ? 'Shared with your Telegram wallet' : 'Website wallet'}</p>
    </div>
    <div className="button-row">
      <Action href="/deposit" variant="light">Add funds</Action>
      {checkout ? <Action href={path('/checkout', checkout)} variant="outline-light">Return to checkout</Action>
        : overview && <Action href="/wallet" variant="outline-light">Open wallet</Action>}
    </div>
  </section>;
}

export function Dashboard({ recent_orders, recent_deposits, now_ts, ready, checkout_product, context }) {
  const { wallet, account } = context;
  return <div className="wrap page account-overview">
    <header className="overview-heading"><div><span className="eyebrow">Account overview</span><h1>Welcome back{account.name && <>, <span>{account.name}</span></>}</h1></div>
      <Action href="/catalogue">Browse products</Action></header>
    {wallet ? <Balance linked={account.linked} wallet={wallet} checkout={checkout_product} overview /> :
      <ConnectWallet context={context} checkout={checkout_product} ready={ready} overview />}
    <nav className="quick-actions" aria-label="Quick actions">
      {[[ '/orders', 'Orders', 'orders' ], [wallet ? '/deposit' : '/wallet', wallet ? 'Add funds' : 'Set up wallet', 'wallet' ],
        [ '/profile', 'Profile', 'productivity' ], [ '/help', 'Get help', 'general' ]].map(([href, name, icon]) =>
        <a href={href} key={href}><Glyph kind={icon} /><strong>{name}</strong><Arrow direction="up" /></a>)}
    </nav>
    {(wallet || recent_orders.length > 0) && <div className="recent-grid">
      <section className="store-section" aria-labelledby="recent-orders-title">
        <div className="section-heading"><h2 id="recent-orders-title">Recent orders</h2>
          {recent_orders.length > 0 && <a className="text-link" href="/orders">View all orders <Arrow /></a>}</div>
        {recent_orders.length > 0 ? <OrderRows orders={recent_orders} /> :
          <div className="overview-empty"><p>Your purchases will appear here.</p><a className="text-link" href="/catalogue">Browse products <Arrow /></a></div>}
      </section>
      {wallet && <section className="store-section" aria-labelledby="recent-deposits-title">
        <div className="section-heading"><h2 id="recent-deposits-title">Recent deposits</h2>
          {recent_deposits.length > 0 && <a className="text-link" href="/wallet#website-deposits">View wallet activity <Arrow /></a>}</div>
        {recent_deposits.length > 0 ? <DepositRows deposits={recent_deposits} now={now_ts} /> :
          <div className="overview-empty"><p>Your website deposits will appear here.</p><a className="text-link" href="/deposit">Add funds <Arrow /></a></div>}
      </section>}
    </div>}
  </div>;
}

export function Wallet({ context, ready, activity, transactions, now_ts, checkout_product }) {
  const { account, wallet, bot_url, csrf_token } = context;
  return <div className="wrap page">
    <Heading title="Your wallet">{account.email}</Heading>
    <div className="wallet-grid">
      {wallet ? <Balance linked={account.linked} wallet={wallet} checkout={checkout_product} /> : <ConnectWallet context={context} ready={ready} />}
      <aside className="card account-card"><h2>Account</h2>
        {wallet && <a href="/orders">View order history <Arrow /></a>}
        {wallet && account.linked && bot_url ? <a href={bot_url} rel="noopener noreferrer">Open Telegram bot <Arrow direction="up" /></a>
          : <a href="/help">Wallet help <Arrow direction="up" /></a>}
        <a href="/password/reset">Set or change password <Arrow /></a>
        <Form action="/logout" csrf={csrf_token}><button type="submit" className="text-link">Sign out</button></Form>
      </aside>
    </div>
    {wallet && <>
      <section className="store-section" id="website-deposits">
        <div className="section-heading"><h2>Website deposits</h2></div>
        {activity.length > 0 ? <DepositRows deposits={activity} now={now_ts} /> :
          <div className="empty compact"><h3>No website deposits yet</h3><p>Deposits you start on the site will appear here.</p>
            <a className="text-link" href="/deposit">Add funds <Arrow /></a></div>}
      </section>
      <section className="store-section" id="transactions" aria-labelledby="transactions-title">
        <div className="section-heading"><h2 id="transactions-title">USDT wallet transactions</h2></div>
        {transactions.length ? <div className="activity-list">{transactions.map((transaction, index) =>
          <div className="history-row wallet-transaction" key={index}>
            <div className="history-title"><strong>{transaction.label}</strong><small>{transaction.date}</small></div>
            <strong className={`history-amount${transaction.credit ? ' wallet-credit' : ''}`}>{transaction.credit ? '+' : '−'}{money(transaction.amount)} <small>USDT</small></strong>
            {transaction.balance != null && <span className="transaction-balance">Balance {money(transaction.balance)} USDT</span>}
          </div>
        )}</div> : <Empty compact><p>Recorded wallet credits and debits will appear here.</p></Empty>}
      </section>
    </>}
  </div>;
}

export function Profile({ countries, context }) {
  const { account, wallet, csrf_token } = context;
  return <div className="wrap page profile-page member-profile">
    <Heading title="Profile" />
    <section className="card profile-settings" aria-labelledby="profile-details">
      <div className="profile-heading"><span className="account-avatar" aria-hidden="true">{account.photo ? <img src={account.photo} alt="" /> : (account.name || account.username || account.email)[0]?.toUpperCase()}</span>
        <h2 id="profile-details">{account.username ? "@"+account.username : "Account details"}</h2></div>
      <Values entries={[[ 'Email', account.email ], ['Wallet', wallet ? (account.linked ? 'Telegram' : 'Email') : account.linked || account.email_wallet ? 'Unavailable' : 'Not set up']]} />
      <Form className="fields profile-form" action="/profile" encType="multipart/form-data" csrf={csrf_token}>
        <label htmlFor="profile-name">Display name</label><input id="profile-name" name="name" autoComplete="name" defaultValue={account.name} maxLength={80} required />
        <label htmlFor="profile-handle">Username (optional)</label>
        <input id="profile-handle" name="username" autoCapitalize="none" spellCheck={false} defaultValue={account.username} placeholder="e.g. alex_24" maxLength={25} aria-describedby="handle-tip" />
        <small id="handle-tip">Start with a letter. Use 3–24 letters, numbers or underscores. Support can find you by username. Keep using your email to sign in.</small>
        <label htmlFor="profile-photo">Profile photo</label>
        <input id="profile-photo" type="file" accept="image/jpeg,image/png,image/webp" name="photo" aria-describedby="photo-tip" />
        <small id="photo-tip">JPG, PNG or WebP up to 5 MB. Only visible to you.</small>
        {account.photo && <label className="remove-photo"><input type="checkbox" name="remove_photo" value="1" /> Remove current photo</label>}
        <button className="button primary" type="submit">Save profile</button>
      </Form>
      </section>
    <section className="card plan-tools"><h2>Country preferences</h2>
      {account.country_request ? <Form className="fields" action="/country" csrf={csrf_token}>
        <p>Pending change to {countries[account.country_request] || account.country_request}</p>
        <input type="hidden" name="requested" value={account.country_request} />
        <input type="hidden" name="request_id" value={account.country_request_id || ''} />
        <button name="action" value="cancel" className="button secondary">Cancel request</button>
      </Form> : <Form className="fields" action="/country" csrf={csrf_token}><Country countries={countries} value={context.country} />
      <button className="button secondary">{context.country?'Request country change':'Confirm country'}</button></Form>}
      {context.country && <small>Changes require support approval.</small>}</section>
    <section className="card profile-security"><Glyph kind="privacy" /><h2>Sign-in &amp; security</h2>
      <p>Use your account email to set a new password.</p><div className="button-row"><Action href="/password/reset">Set or change password</Action>
        {!wallet && <a className="text-link" href="/wallet">Wallet settings <Arrow /></a>}</div>
    </section>
  </div>;
}
