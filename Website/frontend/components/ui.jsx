export function path(base, id, suffix = '') {
  return `${base}/${encodeURIComponent(id)}${suffix}`;
}

export function query(base, values) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) {
    if (value !== '' && value !== undefined && value !== null) params.set(key, value);
  }
  const search = params.toString();
  return search ? `${base}?${search}` : base;
}

export function money(value) {
  const number = Number(value || 0);
  return Number.isFinite(number) ? number.toFixed(6).replace(/(\.\d{2}\d*?)0+$/, '$1') : '0.00';
}

export function Arrow({ direction = 'right' }) {
  return <span className={`arrow arrow-${direction}`} aria-hidden="true" />;
}

export function Glyph({ kind = 'general', size = '' }) {
  return <span aria-hidden="true" className={`glyph glyph-${kind} ${size}`}><i /></span>;
}

export function stockLabel(product) {
  const count = product.available_count ?? product.stock;
  if (product.delivery_minutes > 0 && !count) return 'Est. delivery · ' + product.delivery_minutes + ' min';
  if (count == null) return product.available ? 'In stock' : 'Sold out';
  if (!count) return 'Sold out · 0';
  if (!product.available) return count + ' left · min ' + product.min;
  return count + (product.choices > 1 ? ' across plans' : ' in stock');
}

export function Stock({ product }) {
  const available = product.available;
  return <span className={`stock ${available ? 'in-stock' : 'sold-out'}`}><i />{stockLabel(product)}</span>;
}

export function Action({ href, children, variant = 'secondary', wide = false, arrow = true, ...attributes }) {
  return <a className={`button ${variant}${wide ? ' wide' : ''}`} href={href} {...attributes}>{children}{arrow && <Arrow />}</a>;
}

export function Form({ action, csrf, children, ...attributes }) {
  return <form action={action} method="post" {...attributes}>
    <input type="hidden" name="csrf" value={csrf} />{children}
  </form>;
}

export function Submit({ children, variant = 'primary', wide = false, ...attributes }) {
  return <button type="submit" className={`button ${variant}${wide ? ' wide' : ''}`} {...attributes}>{children} <Arrow /></button>;
}

export function Breadcrumbs({ links = [], current }) {
  return <nav className="breadcrumbs" aria-label="Breadcrumb">
    {links.map(([name, href]) => <a key={href} href={href}>{name}</a>)}
    <span aria-current="page">{current}</span>
  </nav>;
}

export function Heading({ title, children, ...attributes }) {
  return <header className="page-heading" {...attributes}><h1>{title}</h1>{children && <p>{children}</p>}</header>;
}

export function Values({ entries }) {
  return <dl className="key-values">{entries.filter(Boolean).map(([label, value, className]) =>
    <div key={label}><dt>{label}</dt><dd className={className}>{value}</dd></div>
  )}</dl>;
}

export function Empty({ title, children, kind, compact = false }) {
  return <section className={`empty${compact ? ' compact' : ''}`}>
    {kind && <Glyph kind={kind} size="large" />}{title && <h2>{title}</h2>}{children}
  </section>;
}

export function ProductCard({ product }) {
  return <article className={`product-card${product.image_url ? ' has-listing-image' : ''}`}>
    <div className="product-card-media">
      {product.image_url ? <img src={product.image_url} width={product.image_width} height={product.image_height} alt="" loading="lazy" decoding="async" /> : <Glyph kind={product.kind} />}
    </div>
    <div className="product-card-details">
      <div className="product-card-body">
        <h3>{product.name}</h3>
        <div className="product-card-meta"><p>{product.group}{product.term && <><span aria-hidden="true">·</span>{product.term}</>}</p><Stock product={product} /></div>
      </div>
      <div className="product-card-foot">
        <div className="product-price"><strong>{money(product.price)}</strong><small>USDT</small></div>
        <a className="product-open" href={product.public_path || path('/product', product.id)} aria-label={`View ${product.name}`}>View<span className="sr-only"> {product.name}</span> <Arrow direction="up" /></a>
      </div>
    </div>
  </article>;
}

export function Categories({ groups, filters = {}, selected }) {
  return groups.map(({ name, count, kind }) =>
    <a key={name} className="category-tile" data-category={name} href={query('/catalogue', { ...filters, group: name })}
       aria-current={selected === name ? 'true' : undefined}>
      <Glyph kind={kind} /><span><strong>{name || 'All products'}</strong><small>{count} {count === 1 ? 'product' : 'products'}</small></span>
      <Arrow />
    </a>
  );
}

const orderLabels = {
  guest_paid: 'Paid', guest_review: 'In review',
  delivered: 'Delivered', pending: 'Awaiting payment', paid: 'Paid', pending_stock: 'Awaiting stock',
  api_processing: 'Processing', processing: 'Processing', completed: 'Completed', failed: 'Failed',
  expired: 'Expired', refunded: 'Refunded', cancelled: 'Cancelled', rejected: 'Rejected', revoked: 'Delivery revoked',
};
const depositLabels = {
  web_payment_open: 'Awaiting transfer', web_payment_submitted: 'In review', web_payment_verified: 'Credit pending',
  completed: 'Credited', rejected: 'Rejected',
};

function labelFor(labels, status) {
  const name = (status || 'pending').replaceAll('_', ' ');
  return labels[status] || name[0].toUpperCase() + name.slice(1);
}

export function OrderState({ status, revoked }) {
  const state = revoked ? 'revoked' : status;
  const color = ['delivered', 'completed'].includes(state) ? 'positive'
    : ['failed', 'rejected', 'expired', 'cancelled', 'revoked'].includes(state) ? 'negative' : 'attention';
  return <span className={`state ${color}`}><i />{labelFor(orderLabels, state)}</span>;
}

export function DepositState({ status, expired }) {
  const color = status === 'completed' ? 'positive' : expired || status === 'rejected' ? 'negative' : 'attention';
  return <span className={`state ${color}`}><i />
    {expired && status === 'web_payment_open' ? 'Payment window ended' : labelFor(depositLabels, status)}
  </span>;
}

export function OrderRows({ orders }) {
  return <div className="activity-list">{orders.map(order =>
    <a key={order.order_id} className="history-row" href={path('/orders', order.order_id)}>
      <div className="history-title"><strong>{order.product_name}</strong>
        <small>{order.date} · {order.quantity} {order.quantity === 1 ? 'item' : 'items'} · <span className="reference">#{order.order_id}</span></small>
      </div>
      <strong className="history-amount">{order.amount_usdt ? <>{money(order.amount_usdt)} <small>USDT</small></> : null}</strong>
      <OrderState status={order.status} revoked={order.delivery_revoked} /><span className="history-arrow"><Arrow direction="up" /></span>
    </a>
  )}</div>;
}

export function DepositRows({ deposits, now }) {
  return <div className="activity-list">{deposits.map(item =>
    <a key={item.ref_id} className="history-row" href={path('/deposit', item.ref_id)}>
      <div className="history-title"><strong>{item.web_method.label}</strong>
        <small>{item.date} · <span className="reference">{item.ref_id}</span></small>
      </div>
      <strong className="history-amount">{money(item.load_amount)} <small>USDT</small></strong>
      <DepositState status={item.status} expired={item.web_method.kind === 'crypto' && now >= item.web_pay_before} />
      <span className="history-arrow"><Arrow direction="up" /></span>
    </a>
  )}</div>;
}

export function Quantity({ id, product, value, stepper = false, label = 'Quantity', hideLabel = false }) {
  const input = <input id={id} name="quantity" type="number" inputMode="numeric"
    min={product.min} max={product.delivery_minutes ? product.max : Math.min(product.stock, product.max)} defaultValue={value} required />;
  return <>
    <label htmlFor={id} className={hideLabel ? 'sr-only' : undefined}>{label}</label>
    {stepper ? <div className="stepper">
      <button type="button" data-step="-1" aria-label="Decrease quantity">−</button>{input}
      <button type="button" data-step="1" aria-label="Increase quantity">+</button>
    </div> : input}
  </>;
}
