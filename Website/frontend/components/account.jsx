import { Action, Arrow, DepositRows, Empty, Form, Glyph, Heading, OrderRows, Submit, Values, money, path } from './ui';

function ConnectWallet({ context, ready, overview = false, checkout }) {
  return <section className={overview ? 'card overview-connect' : 'card wallet-connection'} aria-labelledby="wallet-title">
    <Glyph kind="wallet" size={overview ? '' : 'large'} />
    {context.account.linked ? <>
      <h2 id="wallet-title">Wallet unavailable</h2><p>Open the Telegram shop to check your wallet.</p>
      {context.bot_url ? <Action href={context.bot_url} variant="primary" rel="noopener noreferrer">Open Telegram bot</Action>
        : <Action href="/help">Get help</Action>}
    </> : ready ? <>
      <h2 id="wallet-title">{overview ? 'Connect your wallet' : 'Connect your Telegram wallet'}</h2>
      <p>{overview ? 'Link Telegram to use your shop balance and see your order history here.' : 'Link the Telegram account you use with the shop to pay with the same balance here.'}</p>
      <Form action="/wallet/link" csrf={context.csrf_token}><Submit>Link Telegram wallet</Submit></Form>
    </> : <>
      <h2 id="wallet-title">Wallet linking is unavailable</h2>
      <p>{overview ? 'You can still browse and check out as a guest.' : 'Try again later or visit the Help Centre.'}</p>
      {overview && <Action href="/help">Get help</Action>}
    </>}
    {checkout && <a className="text-link overview-return" href={path('/checkout', checkout)}>Return to checkout <Arrow /></a>}
  </section>;
}

function Balance({ wallet, checkout, overview = false }) {
  return <section className={`balance-card${overview ? ' overview-balance' : ''}`} aria-labelledby="balance-title">
    <div className={overview ? 'overview-balance-copy' : undefined}>
      {overview ? <div className="overview-balance-top"><Glyph kind="wallet" /><h2 id="balance-title">Available balance</h2></div>
        : <span id="balance-title">Available balance</span>}
      <p className="balance"><strong>{money(wallet.wallet_usdt)}</strong><small>USDT</small></p>
      <p>Shared with your Telegram wallet</p>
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
    <header className="overview-heading"><div><h1>Account overview</h1>{account.name && <p>Welcome back, {account.name}.</p>}</div>
      <Action href="/catalogue">Browse products</Action></header>
    {wallet ? <Balance wallet={wallet} checkout={checkout_product} overview /> :
      <ConnectWallet context={context} checkout={checkout_product} ready={ready} overview />}
    {wallet && <>
      <section className="store-section" aria-labelledby="recent-orders-title">
        <div className="section-heading"><h2 id="recent-orders-title">Recent orders</h2>
          {recent_orders.length > 0 && <a className="text-link" href="/orders">View all orders <Arrow /></a>}</div>
        {recent_orders.length > 0 ? <OrderRows orders={recent_orders} /> :
          <div className="overview-empty"><p>Your purchases will appear here.</p><a className="text-link" href="/catalogue">Browse products <Arrow /></a></div>}
      </section>
      <section className="store-section" aria-labelledby="recent-deposits-title">
        <div className="section-heading"><h2 id="recent-deposits-title">Recent deposits</h2>
          {recent_deposits.length > 0 && <a className="text-link" href="/wallet#website-deposits">View wallet activity <Arrow /></a>}</div>
        {recent_deposits.length > 0 ? <DepositRows deposits={recent_deposits} now={now_ts} /> :
          <div className="overview-empty"><p>Your website deposits will appear here.</p><a className="text-link" href="/deposit">Add funds <Arrow /></a></div>}
      </section>
    </>}
  </div>;
}

export function Wallet({ context, ready, activity, transactions, now_ts, checkout_product }) {
  const { account, wallet, bot_url, csrf_token } = context;
  return <div className="wrap page">
    <Heading title="Your wallet">{account.email}</Heading>
    <div className="wallet-grid">
      {wallet ? <Balance wallet={wallet} checkout={checkout_product} /> : <ConnectWallet context={context} ready={ready} />}
      <aside className="card account-card"><h2>Account</h2>
        {wallet && <a href="/orders">View order history <Arrow /></a>}
        {wallet && bot_url ? <a href={bot_url} rel="noopener noreferrer">Open Telegram bot <Arrow direction="up" /></a>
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

export function Profile({ context, countries = {} }) {
  const { account, wallet, csrf_token } = context;
  return <div className="wrap page profile-page">
    <Heading title="Profile" />
    <section className="card profile-settings" aria-labelledby="profile-details">
      <div className="profile-heading"><span className="account-avatar" aria-hidden="true">{(account.name || account.email)[0]?.toUpperCase()}</span>
        <h2 id="profile-details">Account details</h2></div>
      <Values entries={[[ 'Email', account.email ], ['Telegram wallet', wallet ? 'Connected' : account.linked ? 'Unavailable' : 'Unlinked']]} />
      <Form className="fields profile-form" action="/profile" csrf={csrf_token}>
        <label htmlFor="profile-name">Display name</label><input id="profile-name" name="name" autoComplete="name" defaultValue={account.name} maxLength={80} required />
        <button className="button primary" type="submit">Save display name</button>
      </Form>
      <h2>Country</h2>
      <p>Current country: {countries[account.country] || 'Unconfirmed'}</p>
      <Form className="fields profile-form" action="/profile/country" csrf={csrf_token}>
        {account.country_request ? <>
          <p>Pending change to {countries[account.country_request] || account.country_request}</p>
          <input type="hidden" name="requested" value={account.country_request} />
          <button name="action" value="cancel" className="button secondary">Cancel request</button>
        </> : <>
          <label htmlFor="profile-country">Requested country</label>
          <select id="profile-country" name="country" required defaultValue=""><option value="">Choose country</option>
            {Object.entries(countries).map(([code, name]) => <option key={code} value={code}>{name}</option>)}
          </select>
          <button name="action" value="request" className="button primary">Request country change</button>
        </>}
      </Form>
      <div className="button-row profile-security"><Action href="/password/reset">Set or change password</Action>
        {!wallet && <a className="text-link" href="/wallet">Wallet settings <Arrow /></a>}</div>
    </section>
  </div>;
}
