import { Estimate,Care } from './shopping';
import {
  Action, Arrow, Breadcrumbs, DepositState, Empty, Form, Glyph, Heading, OrderRows, OrderState,
  Quantity, Stock, Submit, Values, money, path, query,
} from './ui';

function Total({ children, amount,rate }) {
  return <div className="total"><span>{children}</span><strong><output data-order-total>{money(amount)}</output> <small>USD</small><small> · <span data-settlement-total>{money(amount)}</span> USDT</small><Estimate amount={amount} rate={rate} /></strong></div>;
}

function DeliveryEstimate({minutes}) {
  return <p className="notice">Estimated delivery on this order page within {minutes} {minutes === 1 ? 'minute' : 'minutes'} after payment confirmation.</p>;
}

export function Checkout({ product, ticket, guest_ticket, guest_methods, maintenance, initial_quantity, cart_quantity, context }) {
  const { wallet, account, csrf_token } = context;
  const estimated = product.delivery_minutes > 0;
  const checkoutReady = !maintenance && (product.available || estimated);
  const estimateField = estimated && <input type="hidden" name="delivery_minutes" value={product.delivery_minutes} />;
  const canPayWallet = Boolean(wallet && ticket && checkoutReady);
  const canPayDirect = Boolean(guest_ticket && checkoutReady);
  const walletTotal = product.price * initial_quantity;
  const walletShort = Boolean(wallet) && wallet.wallet_usdt < walletTotal;
  const checkoutPath = path('/checkout', product.id);
  const prices = canPayDirect && canPayWallet && product.guest_price !== product.price
    ? [['Wallet price per item', `${money(product.price)} USD`], ['Direct price per item', `${money(product.guest_price)} USD`]]
    : [['Price per item', `${money(canPayDirect ? product.guest_price : product.price)} USD`]];
  return <div className="wrap page">
    <Breadcrumbs links={[[ 'Shop', '/catalogue' ], cart_quantity ? ['Cart', '/cart'] : [product.name, path('/product', product.id)]]} current="Checkout" />
    <Heading title="Checkout" />
    <div className="checkout-grid">
      <aside className="card sticky-panel checkout-summary" aria-labelledby="checkout-summary-title">
        <h2 id="checkout-summary-title">Order summary</h2>
        <div className="line-product">
          {product.image_url ? <img className="cart-image" src={product.image_url} width="58" height="50" alt="" /> : <Glyph kind={product.kind} />}
          <div><strong>{product.name}</strong><small>{product.group}{product.term && ` · ${product.term}`}</small></div><Stock product={product} />
        </div>
        <Values entries={[...prices, wallet && ['Wallet balance', `${money(wallet.wallet_usdt)} USDT`]]} />
        <p className="subtext">Fixed store rate · 1 USD = 1 USDT. Follow the exact payment instructions for your selected method.</p>
        {checkoutReady && estimated && <p className="notice">Estimated delivery within {product.delivery_minutes} min after payment confirmation.</p>}
        {checkoutReady && !estimated && product.supplier && <p className="notice">This plan may use supplier stock. If supplier availability changes, delivery may take longer.</p>}
        <a className="text-link" href="/help#checkout" target="_blank" rel="noopener noreferrer" aria-label="Checkout help (opens in a new tab)">Checkout help <Arrow /></a>
      </aside>
      <section className="card checkout-payment" aria-labelledby="checkout-payment-title" data-checkout-methods
        data-initial-method={canPayDirect && walletShort ? 'direct' : 'wallet'}>
        <h2 id="checkout-payment-title">Payment options</h2>
        {!checkoutReady ? <p className="notice">{maintenance ? 'Checkout is temporarily paused.' : 'This product is currently sold out.'}</p> : <>
          {canPayDirect && canPayWallet && <div className="checkout-method-buttons" role="group" aria-label="Payment option" data-checkout-choices hidden>
            <button type="button" className="button secondary" data-checkout-method="wallet" aria-controls="checkout-wallet" aria-pressed="false">Wallet</button>
            <button type="button" className="button secondary" data-checkout-method="direct" aria-controls="checkout-direct" aria-pressed="false">Direct payment</button>
          </div>}
          {canPayWallet && <div className="checkout-method" id="checkout-wallet" data-checkout-panel="wallet">
            <h3>Pay with your wallet</h3>
            <Form action={checkoutPath} className="fields" data-unit-price={product.price} data-balance={wallet.wallet_usdt} csrf={csrf_token}>
              <input type="hidden" name="ticket" value={ticket} /><Quantity id="quantity" product={product} value={initial_quantity} stepper />
              <Total rate={context.ngn} amount={walletTotal}>Total</Total>
              <p className="notice" data-funds-warning hidden={!walletShort}>Your wallet balance is below the order total.</p>
              {estimateField}
              <Submit wide data-order-pay disabled={walletShort}>Pay from wallet</Submit>
            </Form>
            <a className="text-link action-link" data-checkout-resume href={query("/deposit", { product: product.id, quantity: initial_quantity })}>Add funds to wallet <Arrow direction="up" /></a>
          </div>}
          {canPayDirect && <div className="checkout-method" id="checkout-direct" data-checkout-panel="direct">
            <h3>{account ? 'Direct payment' : 'Guest checkout'}</h3>
            {account ? <p>We’ll send your receipt to {account.email}. Once payment is confirmed, you can track this purchase in <a href="/orders">Orders</a>.</p>
              : <p>We’ll email you a private link to follow your order and open your delivery.</p>}
            <Form className="fields" data-unit-price={product.guest_price} action={`${checkoutPath}/${account ? 'direct' : 'guest'}`} csrf={csrf_token}>
              <input type="hidden" name="guest_ticket" value={guest_ticket} />
              {!account && <><label htmlFor="guest-email">Email for your order</label><input id="guest-email" name="guest_email" type="email" autoComplete="email"
                maxLength={254} placeholder="you@example.com" required /></>}
              <Quantity id="guest-quantity" product={product} value={initial_quantity} stepper />
              <label htmlFor="guest-method">Payment method</label><select id="guest-method" name="method" required>
                {guest_methods.map(method => <option key={method.id} value={method.id}>{method.label}</option>)}
              </select>
              <Total rate={context.ngn} amount={product.guest_price * initial_quantity}>Order total</Total>
              {estimateField}
              <Submit wide data-order-pay>Continue to payment</Submit>
            </Form>
          </div>}
          {!canPayWallet && <div className="checkout-wallet-link">
            {account ? <Action data-checkout-resume href={query("/wallet", { product: product.id, quantity: initial_quantity })}>Set up your wallet</Action> :
              <Action data-checkout-resume href={query('/login', { product: product.id, quantity: initial_quantity })} variant={canPayDirect ? 'secondary' : 'primary'}>
                {canPayDirect ? 'Sign in to use wallet' : 'Sign in to buy'}
              </Action>}
          </div>}
        </>}
      </section>
    </div>
  </div>;
}

export function Deposit({ methods, minimum, form_id, context }) {
  const suggestions = [5, 10, 25, 50].filter(value => value >= minimum);
  return <div className="wrap page">
    <Breadcrumbs links={[[ 'Wallet', '/wallet' ]]} current="Add funds" />
    <Heading title="Add funds">Choose a payment method and how much to add to your USDT wallet.</Heading>
    {methods.length ? <Form className="detail-grid" action="/deposit" csrf={context.csrf_token}>
      <input type="hidden" name="form_id" value={form_id} />
      <fieldset className="card method-selector"><legend className="sr-only">Payment method</legend><span className="eyebrow">01 / Funding</span><h2>Payment method</h2>
        {methods.map((method, index) => <label className="method-option" key={method.id}>
          <input type="radio" name="method" value={method.id} defaultChecked={index === 0} required />
          <Glyph kind={method.kind === 'crypto' ? 'wallet' : 'general'} />
          <span className="method-copy"><strong>{method.label}</strong>
            <small>{method.kind === 'crypto' ? 'Verify with a transaction hash' : method.kind === 'korapay' ? 'NGN · Automatic confirmation' : `${method.unit} · Shop review required`}</small></span>
        </label>)}
      </fieldset>
      <section className="card sticky-panel"><span className="eyebrow">02 / Amount</span><h2>Amount to add</h2><div className="fields">
        <label htmlFor="amount">Deposit amount</label>
        <div className="prefix-input"><input id="amount" name="amount" type="number" inputMode="decimal" min={minimum} step="0.01" placeholder={minimum} required /><span>USDT</span></div>
        <p className="subtext">Minimum {minimum} USDT</p>
        {suggestions.length > 0 && <div className="suggested-amounts" aria-label="Suggested amounts">
          {suggestions.map(value => <button key={value} type="button" data-amount={value}>{value} USDT</button>)}</div>}
        <Submit wide>Continue to payment</Submit>
      </div></section>
    </Form> : <Empty title="No deposit methods available" kind="wallet">
      <p>Check back later or visit the Help Centre.</p><Action href="/help">Payment help</Action>
    </Empty>}
  </div>;
}

function Copy({ value, children = 'Copy' }) {
  return <button className="button secondary" type="button" data-copy-value={value}>{children}</button>;
}

function SummaryRef({ title, value }) {
  return <div className="summary-ref"><span>{title}</span><code>{value}</code><Copy value={value} /></div>;
}

function DeliveryItems({ items }) {
  return items.map((item, index) => <div className="delivery" key={index}><pre>{item}</pre>
    <button type="button" className="button secondary" data-copy-item>Copy</button></div>);
}

function KoraInstructions({ row, expired, action, csrf, ready, url }) {
  return <>
    <h2>Pay with KoraPay</h2>
    <p>Amount due <strong>₦{money(row.web_pay_amount)}</strong></p>
    {expired ? <p className="notice">This payment window ended. If you already paid, check the payment below.</p> :
      url ? <Action href={url} variant="primary">Continue to KoraPay</Action> :
      ready ? <Form action={action} csrf={csrf}><Submit name="korapay_action" value="start">Open KoraPay checkout</Submit></Form> :
      <p>Sign in to an eligible account to open a KoraPay checkout.</p>}
    <div className="verify-section">
      <Form action={action} csrf={csrf}><Submit variant="secondary">Check payment</Submit></Form>
    </div>
    <div data-deposit-watch={`${action}/status`} data-current-status={row.status} />
  </>;
}

function Instructions({ row, seconds, expired, type, action, csrf, kora }) {
  const method = row.web_method;
  if (method.kind === 'korapay') return <KoraInstructions row={row} expired={expired} action={action} csrf={csrf} {...kora} />;
  const crypto = method.kind === 'crypto';
  return <>
    {expired && (crypto || type === "order") ? <><h2>Verify an earlier transfer</h2><p className="notice">If you sent the transfer before the payment window ended, check it below.</p></> : <>
      <div data-payment-instructions>
        <h2>{crypto ? 'Make your transfer' : 'Complete your payment'}</h2>
        {crypto ? <p>Send USDT on <strong>{method.network_label}</strong> using the exact amount below. The extra digits identify this {type}.</p>
          : <p className="multiline">{method.instructions}</p>}
        <div className="copy-value"><div><span>Amount to send</span><strong>{row.web_pay_amount} {method.unit}</strong></div>
          <Copy value={row.web_pay_amount}>Copy amount</Copy></div>
        {method.destination && <div className="copy-value"><div><span>{crypto ? 'Receiving address' : 'Pay ID'}</span><code>{method.destination}</code></div><Copy value={method.destination} /></div>}
        {!crypto && type === "order" && <p className="countdown" data-seconds-left={seconds} aria-live="off" />}
        {crypto && <div className="qr-panel"><img src={`${action}/qr`} width="118" height="118" alt="QR code for the receiving address" />
          <div><strong>Scan the address</strong><p>Use the network and amount shown above.</p>
            <p className="countdown" data-seconds-left={seconds} aria-live="off" /></div></div>}
      </div>
      <p className="notice" data-expired-message hidden>The payment window ended. You can still check an earlier transfer below.</p>
    </>}
    <div className="verify-section">
      <h2>{crypto ? 'Verify your transfer' : 'Submit payment reference'}</h2>
      <Form className="fields" action={action} csrf={csrf}>
        <label htmlFor="reference">{crypto ? 'Transaction hash' : 'Transaction reference'}</label>
        <input id="reference" name="reference" defaultValue={row.web_last_hash || ''} placeholder={crypto ? '0x…' : 'Reference from your payment receipt'}
          maxLength={128} autoComplete="off" spellCheck={false} required />
        <Submit>{crypto ? 'Check transfer' : 'Submit for review'}</Submit>
      </Form>
    </div>
  </>;
}

function Submitted({ row, action, children }) {
  return <><h2>Payment submitted</h2><p>{children}</p>
    <Values entries={[[ 'Transaction reference', row.web_reference, 'reference' ]]} />
    <div data-deposit-watch={`${action}/status`} data-current-status={row.status} /></>;
}

const declinedTitle = 'Payment wasn’t approved';

export function DepositDetail({ row, checkout_product, seconds_left, expired, korapay_ready, korapay_checkout_url, context }) {
  const method = row.web_method;
  const state = row.status;
  const action = path('/deposit', row.ref_id);
  return <div className="wrap page">
    <Breadcrumbs links={[[ 'Wallet', '/wallet' ], ['Add funds', '/deposit']]} current="Deposit details" />
    <Heading title={state === 'completed' ? 'Deposit credited' : 'Deposit details'}><DepositState status={state} expired={expired} /></Heading>
    <div className="detail-grid">
      <section className="card payment-card">{state === 'web_payment_open' ?
        <Instructions row={row} type="deposit" seconds={seconds_left} expired={expired} action={action} csrf={context.csrf_token}
          kora={{ ready: korapay_ready, url: korapay_checkout_url }} />
        : state === 'web_payment_submitted' ? <Submitted row={row} action={action}>The shop will review your payment reference before crediting your wallet.</Submitted>
          : state === 'web_payment_verified' ? <>
            <h2>Transfer confirmed</h2><p>Your wallet credit is processing.</p>
            <Form action={action} csrf={context.csrf_token}><Submit>Refresh balance</Submit></Form>
          </> : state === 'completed' ? <>
            <Glyph kind="wallet" size="large" /><h2>Funds added to your wallet</h2><p>Your updated balance is available in your wallet.</p>
            <Action href={checkout_product ? path('/checkout', checkout_product) : '/catalogue'} variant="primary">{checkout_product ? 'Return to checkout' : 'Browse products'}</Action>
          </> : <><h2>{declinedTitle}</h2><p>Have your deposit reference ready when you contact support.</p><Action href="/help">Visit Help Centre</Action></>}
      </section>
      <aside className="card sticky-panel"><h2>Deposit summary</h2>
        <Values entries={[
          ['Wallet credit', `${money(row.load_amount)} USDT`], ['Payment method', method.label],
          ['Payment amount', `${row.web_pay_amount} ${method.unit}`], ['Created', row.date],
        ]} />
        <SummaryRef title="Deposit reference" value={row.ref_id} />
        <a className="text-link action-link" href="/help">Deposit help <Arrow direction="up" /></a>
      </aside>
    </div>
  </div>;
}

function GuestPayment({ row, order, items, seconds, action, csrf, kora }) {
  const state = row.status;
  const checkout = query(path('/checkout', row.guest_product_id), {quantity: row.guest_quantity});
  const expired = seconds <= 0 || state === 'web_payment_expired';
  if (!row.guest_receipt_sent && (expired || state === "cancelled")) {
    return <><h2>Payment window ended</h2><Action href={checkout}>Start a new checkout</Action></>;
  }
  if (!row.guest_receipt_sent) {
    return <><h2>Send your order link</h2><p>We’ll open payment once the order link has been sent to {row.guest_email}.</p>
      <Form className="fields" action={action} csrf={csrf}><Submit>Send order email</Submit></Form>
      <Form action={action} csrf={csrf}><Submit name="cancel" value="1" variant="secondary">Cancel and change email</Submit></Form></>;
  }
  if (state === 'web_payment_open' || state === 'web_payment_expired') {
    return <>{row.delivery_minutes > 0 && <DeliveryEstimate minutes={row.delivery_minutes} />}{!row.delivery_minutes && state === 'web_payment_expired' && <p className="notice">Stock is no longer reserved. If you already paid, check your payment below. Delivery may have to wait for restocking.</p>}<Instructions row={row} type="order" seconds={seconds} expired={expired} action={action} csrf={csrf} kora={kora} />
      {expired && <p className="line-note">Need a new payment window? <a href={checkout}>Start a new checkout</a> if you haven’t paid.</p>}</>;
  }
  if (state === 'web_payment_submitted') {
    return <Submitted row={row} action={action}>We’ll post your delivery here after payment is verified. {!(row.delivery_minutes > 0) && 'Stock is held for up to 30 minutes during review. If it sells out, delivery may wait for restocking.'}</Submitted>;
  }
  if (['web_payment_verified', 'completed'].includes(state)) {
    return <><h2>{items.length ? 'Your delivery is ready' : 'Payment confirmed'}</h2>
      {items.length ? <><p>Save the details below. You can return to this receipt using your order email.</p><DeliveryItems items={items} /></>
        : order.delivery_revoked ? <p className="notice">Delivery access has been revoked. Contact support with your order reference.</p>
          : order.status === 'paid' && order.delivery_minutes > 0 ? <DeliveryEstimate minutes={order.delivery_minutes} />
          : order.status === 'guest_review' ? <p>Your delivery is under review. Keep your order reference handy if you contact support.</p>
            : <><p>We’re preparing your delivery. You can reopen this page from your order email.</p>
              <Form className="fields" action={action} csrf={csrf}><Submit>Check delivery</Submit></Form></>}
    </>;
  }
  return <><h2>{declinedTitle}</h2><p>Have your order reference ready when you contact support.</p></>;
}

export const guestOrderTitle = ({ row }) => row.status === 'completed' ? 'Order receipt' : 'Order payment';

function Review({ action, context }) {
  return <section className="store-section card">
    <h2>Review your purchase</h2>
    <p>Your rating and review can appear publicly after moderation. Keep order references, personal details and access codes private.</p>
    <Form className="fields" csrf={context.csrf_token} action={action + '/review'}>
      <label>Rating<select name="rating" defaultValue="" required><option value="" disabled>Choose stars</option>
        {[5,4,3,2,1].map(n=><option key={n} value={n}>{n} out of 5</option>)}</select></label>
      <label>Your experience<textarea required name="review" minLength={5} maxLength={600} rows={4} /></label>
      <Submit>Submit review</Submit>
    </Form>
  </section>;
}

function IndependentReview({ context, items }) {
  if (!context.trust || !items?.length) return null;
  return <section className="store-section card">
    <h2>How was your experience with {context.shop_name}?</h2>
    <p>Share what went well or what could improve, from checkout to delivery. This optional review is public on Trustpilot. Leave out your order number, email and access details.</p>
    <a className="text-link" href={context.trust} rel="noopener noreferrer" target="_blank">Review {context.shop_name} on Trustpilot ↗</a>
  </section>;
}

export function GuestOrder({ account_order, care, can_review, row, order, items, seconds_left, korapay_ready, korapay_checkout_url, context }) {
  const method = row.web_method;
  const action = path('/guest/orders', row.ref_id);
  return <div className="wrap page">
    <Breadcrumbs links={[[ 'Shop', '/catalogue' ]]} current={account_order ? 'Order' : 'Guest order'} />
    <Heading title={row.guest_product_name}>{row.status === 'completed' ? 'Order receipt' : account_order ? 'Order payment' : 'Guest order payment'}</Heading>
    <div className="detail-grid">
      <section className="card payment-card"><GuestPayment row={row} order={order} items={items} seconds={seconds_left} action={action} csrf={context.csrf_token}
          kora={{ ready: korapay_ready, url: korapay_checkout_url }} /></section>
      <aside className="card sticky-panel"><h2>Order summary</h2>
        <Values entries={[
          ['Quantity', row.guest_quantity], ['Order total', `${money(row.expected_usdt)} USDT`], ['Method', method.label],
          ['Payment amount', `${row.web_pay_amount} ${method.unit}`], ['Order email', row.guest_email, 'reference'],
        ]} />
        <SummaryRef title="Order reference" value={row.ref_id} />
        {account_order && <a className="text-link action-link" href="/orders">My orders <Arrow /></a>}
        <a className="text-link action-link" href="/help">Get order help <Arrow /></a>
      </aside>
    </div>
    <Care care={care} order={order} context={context} guest />
    <IndependentReview context={context} items={items} />
    {can_review && <Review context={context} action={action} />}
  </div>;
}

export function Orders({ orders, q, status, order_filters, page, total_pages }) {
  return <div className="wrap page order-hub">
    <Heading title="Your orders">Track your purchases and open your digital deliveries.</Heading>
    <form className="order-filters card" action="/orders" method="get">
      <div><label htmlFor="order-search">Search orders</label><input id="order-search" name="q" type="search" maxLength={100} defaultValue={q} placeholder="Product or order reference" /></div>
      <div><label htmlFor="order-status">Status</label><select id="order-status" name="status" defaultValue={status}>
        {Object.entries(order_filters).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select></div>
      <button type="submit" className="button primary">Filter</button>{(q || status) && <Action href="/orders" arrow={false}>Clear</Action>}
    </form>
    {orders.length ? <>
      <OrderRows orders={orders} />
      {total_pages > 1 && <nav className="order-pagination" aria-label="Order pages">
        {page > 1 && <Action href={query('/orders', { q, status, page: page - 1 })} arrow={false}>Previous</Action>}
        <span>Page {page} of {total_pages}</span>
        {page < total_pages && <Action href={query('/orders', { q, status, page: page + 1 })} arrow={false}>Next</Action>}
      </nav>}
    </> : q || status ? <Empty title="No matching orders"><p>Try a different product, reference, or status.</p>
      <Action href="/orders" arrow={false}>Clear filters</Action></Empty> : <Empty title="No orders yet" kind="orders">
      <p>Orders will appear here after you place them.</p><Action href="/catalogue" variant="primary">Browse products</Action></Empty>}
  </div>;
}

export function OrderDetail({ care, order, items, context, can_review }) {
  return <div className="wrap page">
    <Breadcrumbs links={[[ 'Orders', '/orders' ]]} current={`Order ${order.order_id}`} />
    <Heading title={order.product_name}><OrderState status={order.status} revoked={order.delivery_revoked} /></Heading>
    <div className="detail-grid">
      <section className="card"><h2>Delivery</h2>
        {items.length ? <><p>Open or copy the details below.</p><DeliveryItems items={items} /></>
          : order.delivery_revoked ? <p className="notice">Delivery access for this order has been revoked.</p>
            : order.status === 'paid' && order.delivery_minutes > 0 ? <DeliveryEstimate minutes={order.delivery_minutes} />
            : order.error_message ? <p className="notice">{order.error_message}</p>
              : <p>{['api_processing', 'pending_stock', 'paid', 'processing'].includes(order.status)
                ? 'Your order is processing. Check back here for delivery updates.' : 'There are no delivery details for this order yet.'}</p>}
      </section>
      <aside className="card sticky-panel"><h2>Order summary</h2>
        <Values entries={[
          ['Order reference', order.order_id, 'reference'], ['Placed', order.date], ['Quantity', order.quantity],
          order.amount_usdt ? ['Total', `${money(order.amount_usdt)} USDT`] : order.amount_inr ? ['Total', `${money(order.amount_inr)} INR`] : null,
        ]} />
        <div className="button-row"><Copy value={order.order_id}>Copy order reference</Copy>
          <a className="text-link" href="/help#support-contact">Contact support <Arrow direction="up" /></a></div>
      </aside>
    </div>
    <Care care={care} order={order} context={context} />
    <IndependentReview context={context} items={items} />
    {can_review && <Review context={context} action={path('/orders', order.order_id)} />}
  </div>;
}
