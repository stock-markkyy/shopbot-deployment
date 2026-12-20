import { useState } from 'react';
import { Heading, Form, money, stockLabel, path } from './ui';
import { naira, planMonths } from './collections';
import styles from './market.module.css';

export function Finder({context:c, products, estimate_rate:rate, maintenance, saved, budget}) {
  const [currency, setCurrency] = useState(budget?.currency || 'USD');
  const [amount, setAmount] = useState(budget?.amount || '');
  const [group, setGroup] = useState('');
  const [onlySaved, setOnlySaved] = useState(false);
  const initial = (budget?.plans || []).filter(id => products.some(p=>p.id===id));
  const [picked, setPicked] = useState(initial);
  const factor = currency === 'USD' ? 1 : rate;
  const price = p => Math.round(p.price * p.min * 1e6) / 1e6;
  const format = value => currency === 'USD' ? money(value) + ' USD' : '≈ ' + naira(value * rate);
  const chosen = products.filter(p => picked.includes(p.id));
  const total = chosen.reduce((v,p) => v + price(p),0);
  const limit = amount ? Number(amount) : Infinity;
  const within = p => (price(p) + total) * factor <= limit + 1e-8;
  const matches = products.filter(p => (!group || p.group === group) && (!onlySaved || saved.includes(p.id))
    && !picked.includes(p.id) && within(p));
  const first = products[0];
  return <div className="wrap page plan-tools">
    <Heading title="Subscription budget finder">Set a spending limit for today. Combine up to four plans and see what fits before checkout.</Heading>
    {!maintenance && first && !group && !picked.length && !onlySaved && !amount && <section>
      <h2>Which plan has the lowest upfront price?</h2>
      <p>Among the options below, <a className="text-link" href={first.public_path}>{first.name}</a> starts at {money(price(first))} USD
        {rate ? ' (about ' + naira(price(first)*rate) + ')' : ''} for {first.min} {first.min === 1 ? 'unit' : 'units'}. Prices cover the full listed term.</p>
    </section>}
    <section className="card plan-tools">
      <form className={styles.controls} method="post" action="/plan-finder" onSubmit={e=>{if(!c.account)e.preventDefault();}}>
        <input type="hidden" name="csrf" value={c.csrf_token}/>
        {picked.map(id=><input type="hidden" key={id} name="selected" value={id}/>)}
        <label>Upfront budget<input type="number" min="0.001" max="9999999999" step="0.001" required name="amount" value={amount} placeholder="Any amount" onChange={e=>setAmount(e.target.value)}/></label>
        <label>Currency<select name="currency" value={currency} onChange={e=>{setCurrency(e.target.value);setAmount('');}}>
          <option>USD</option><option disabled={!rate}>NGN</option></select></label>
        {c.account ? <button disabled={!factor} className="button primary">{picked.length?'Save budget & selection':'Save budget'}</button> : <a className="text-link" href="/login">Sign in to save your budget</a>}
      </form>
      {budget?.plans?.length>initial.length && <p>Some saved plans are unavailable. Only current options are included.</p>}
      {budget && <Form csrf={c.csrf_token} action="/plan-finder"><button name="clear" value="1" className="text-link">Forget saved limit of {budget.amount} {budget.currency}</button></Form>}
      <p>Monthly figures are averages. Each plan is paid in full. {rate ? 'Naira estimates use ' + Number(rate).toLocaleString('en-US') + ' NGN per USD' + (c.reference_date ? ' on ' + c.reference_date : '') + '.' : 'Naira estimates are unavailable. Select USD.'} Confirm the amount and region at checkout.</p>
    </section>
    {maintenance ? <p>Checkout is paused. Check back later for available plans.</p> : factor ? <>
      {chosen.length>0 && <section className="card plan-tools">
        <h2>Current total · {format(total)}</h2>
        {chosen.map(p=><div className={styles.row} key={p.id}><a className="text-link" href={p.public_path}>{p.name}</a><span>{format(price(p))}</span>
          <button className="text-link" onClick={()=>setPicked(picked.filter(id=>id!==p.id))}>Remove</button></div>)}
        {amount && <strong>{format(Math.abs(Number(amount)/factor-total))} {total*factor>limit+1e-8?'over budget':'remaining'}</strong>}
        <a className="text-link" href={'/compare?'+picked.map(id=>'id='+encodeURIComponent(id)).join('&')}>Compare selected plans →</a>
      </section>}
      <section className="card plan-tools">
        <div className={styles.controls}><label>Category<select value={group} onChange={e=>setGroup(e.target.value)}><option value="">All categories</option>
          {[...new Set(products.map(p=>p.group))].map(g=><option key={g}>{g}</option>)}</select></label>
          {c.account && <button className="text-link" aria-pressed={onlySaved} onClick={()=>setOnlySaved(!onlySaved)}>{onlySaved?'Show all plans':'Check my wishlist'}</button>}
        </div>
        <h2 aria-live="polite">{matches.length} {matches.length===1?'match':'matches'} {onlySaved?'in your wishlist':''}</h2>
        {!matches.length && <p>Try another category or increase your budget. <a className="text-link" href="/catalogue">Browse all products</a></p>}
        {matches.map(p=><div key={p.id} className={styles.row}>
          <div><a className="text-link" href={p.public_path}>{p.name}</a><small>{[p.term,p.min>1 && p.min+' units minimum',stockLabel(p)].filter(Boolean).join(' · ')}</small></div>
          <div><strong>{format(price(p))}</strong>{planMonths(p)>1 && <small>{format(price(p)/planMonths(p))}/month</small>}</div>
          <div><button type="button" disabled={picked.length>=4} className="button" onClick={()=>setPicked([...picked,p.id])}>Select</button>
            {c.account && !saved.includes(p.id) && <Form csrf={c.csrf_token} action={path('/saved',p.id)}><button className="text-link">Save to wishlist</button></Form>}</div>
        </div>)}
      </section>
    </> : null}
    <h2>Does selecting a plan reserve it?</h2>
    <p>No. This calculator uses current minimum quantities and prices. Open the product to check its activation rules and place an order. <a className="text-link" href="/nigeria">See the Nigeria price guide</a>.</p>
  </div>;
}

export function Supplier({context:c,supplier,offers,countries}) {
  const approved=supplier?.state==='Approved';
  return <div className="wrap page plan-tools">
    <Heading title="Supply Stock Markky">Propose authorized digital products for our catalogue. Stock Markky reviews each business and offer before any listing goes live.</Heading>
    {!c.account ? <p><a href="/login" className="button primary">Sign in to apply</a> Return to this page after signing in.</p> :
      <section className="card plan-tools">
        {supplier && <h2>{supplier.company} · {supplier.state}</h2>}
        {(!supplier || approved) ? <Form className="fields" action="/sell" csrf={c.csrf_token}>
          <h2>{approved?'Propose a product':'Business application'}</h2>
          <p>Only submit business information you can share with Stock Markky for review. Do not send ID documents, passwords, keys or customer data.</p>
          {approved ? <>
            <label>Product and duration<input required name="name" minLength="2" maxLength="100"/></label>
            <label>Eligible countries<input required name="region" minLength="2" maxLength="80"/></label>
            <label>Supply cost per unit in USD<input type="number" required min="0.001" max="999999.999" step="0.001" name="cost"/></label>
            <label>Delivery format, activation and replacement terms<textarea name="terms" required minLength="2" maxLength="400"/></label>
          </> : <>
            <label>Registered business name<input required name="company" minLength="2" maxLength="90"/></label>
            <label>Registration country<select name="country" required defaultValue=""><option value="">Select country</option>
            {Object.entries(countries).map(([code,label])=><option key={code} value={code}>{label}</option>)}</select></label>
            <label>Public business registration reference<input name="reference" minLength="2" maxLength="80" required/></label>
            <p>Our team will use your account email for the review.</p>
          </>}
          <label><input type="checkbox" name="rights" value="1" required/> I represent this business and have permission to resell the products I offer.</label>
          <button className="button primary" name="action" value={approved?'offer':'apply'}>Submit for review</button>
        </Form> : <p>{supplier.state==='Pending'?'Check back here for your review status.':'Contact support about your application.'}</p>}
      </section>}
    {offers.length>0 && <section className="card plan-tools"><h2>Latest proposals</h2><p>Accepted offers can enter catalogue review. Pricing, fulfilment and settlement require a separate agreement.</p>
      {offers.map(o=><div key={o._id} className={styles.row}><strong>{o.name}<small>{o.region} · {o.cost} USD</small></strong><span>{o.state}</span>
       {['Pending','Accepted'].includes(o.state) && <Form csrf={c.csrf_token} action="/sell"><input type="hidden" name="offer" value={o._id}/><button className="text-link" name="action" value="withdraw">Withdraw</button></Form>}</div>)}</section>}
    <a className="text-link" href="/help#support-contact">Contact support</a>
  </div>;
}
