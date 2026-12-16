import { useEffect, useState } from 'react';
import { Form, Heading, Action, money, path } from './ui';
import { Tile } from './showcase';

export function Country({countries, value, suggested}) {
  return <><label htmlFor="country">Country</label>
    <select id="country" name="country" required autoComplete="country" defaultValue={value || suggested || ''}>
      <option value="">Select your country</option>
      {Object.entries(countries || {}).map(([code,name])=><option key={code} value={code}>{name}</option>)}
    </select>
    {!value && <small>{suggested ? 'Suggested from your IP. Confirm or change before saving. ' : 'Choose your country before saving. '}
      Location data by <a href="https://www.maxmind.com" target="_blank" rel="noreferrer">MaxMind GeoLite2</a>.</small>}</>;
}

export function Estimate({rate,amount}) {
  return rate ? <small className="estimate" data-rate={rate}>≈ ₦{Math.round(rate*amount).toLocaleString('en-US')}</small> : null;
}

let catalogue;
export function Suggestions({id}) {
  const [results,setResults] = useState([]);
  useEffect(()=>{
    const input=document.getElementById(id);
    if(!input) return;
    let timer, track, active=true;
    const search=()=>{
      const q=input.value.trim().toLowerCase();
      clearTimeout(timer); clearTimeout(track);
      if (!q) return setResults([]);
      const csrf=document.querySelector('meta[name="shop-form"]')?.content;
      if(csrf && q.length>1) track=setTimeout(()=>fetch('/search-event',{method:'POST',body:new URLSearchParams({csrf,q})}).catch(()=>{}),1100);
      timer=setTimeout(async()=>{
        try {
          catalogue ||= fetch('/browse-data').then(r=>r.json());
          const items=await catalogue;
          if(active && q===input.value.trim().toLowerCase()) setResults(items.filter(p=>p.query.includes(q)).slice(0,5));
        } catch {catalogue=null;}
      },130);
    };
    const close=e=>{if(!input.parentElement.contains(e.target)||e.key==='Escape') setResults([]);};
    input.addEventListener('input',search);
    document.addEventListener('pointerdown',close);
    document.addEventListener('keydown',close);
    return ()=>{active=false;clearTimeout(timer);clearTimeout(track);input.removeEventListener('input',search);document.removeEventListener('pointerdown',close);document.removeEventListener('keydown',close);};
  },[id]);
  return results.length ? <nav className="quick-results" aria-label="Suggested products">{results.map(p=>
    <a key={p.id} href={p.path}>{p.image ? <img width="30" height="30" alt="" src={p.image}/> : <b>{p.name[0]}</b>}<span>{p.name}<small>{p.group}</small></span></a>)}</nav> : null;
}

export function PlanTools({product:p,variants=[],saved,waiting,context:c}) {
  useEffect(()=>{
    let old=[];
    try { old=JSON.parse(decodeURIComponent(document.cookie.split('; ').find(x=>x.startsWith('recent_plans='))?.split('=')[1]||'[]')); } catch {}
    const ids=[p.id,...(Array.isArray(old)?old:[]).filter(id=>typeof id==='string' && id!==p.id)].slice(0,10);
    document.cookie='recent_plans='+encodeURIComponent(JSON.stringify(ids))+'; Path=/; Max-Age=2592000; Secure; SameSite=Lax';
  },[p.id]);
  return <div className="plan-tools">
    {variants.length>1 && <><h3>{p.family} plans</h3>{variants.map(v=><a className="variant-row" key={v.id} href={v.public_path} aria-current={p.id===v.id?'page':undefined}>
      <span>{v.variant||v.name}{!v.available && <small>Sold out</small>}</span><b>{money(v.price)} USDT<Estimate rate={v.ngn} amount={v.price}/></b></a>)}</>}
    <div className="button-row">
      {c.account ? <Form csrf={c.csrf_token} action={path('/saved',p.id)}>
        {saved && <input type="hidden" name="remove" value="1"/>}<button className="text-link">{saved?'Remove from wishlist':'♡ Save to wishlist'}</button></Form> :
        <a className="text-link" href="/login">Sign in to save</a>}
      <a href={'/compare?id='+encodeURIComponent(p.id)} className="text-link">Compare plans</a>
    </div>
    {!p.available && (waiting ? <a href="/saved">Manage stock alert</a> : c.account ?
      <Form csrf={c.csrf_token} action={path('/alerts/stock',p.id)}><button className="button secondary">Email me when available</button></Form> :
      <a className="text-link" href="/login">Sign in for a restock alert</a>)}
  </div>;
}

export function Care({care,order,guest,context}) {
  if(!care) return null;
  const action=path(guest?'/aftercare/guest':'/aftercare/wallet',order.order_id);
  return <section className="store-section card plan-tools">
    <h2>Manage this order</h2>
    {care.reorder && <div><Action href={path('/checkout',care.reorder)}>Order again</Action><p>Review the current price and quantity before paying.</p></div>}
    <h3>Expiry reminder</h3>
    <Form className="fields" action={action} csrf={context.csrf_token}>
      {care.reminder ? <p>Selected expiry date · {care.reminder}</p> : <><label>Expiry date<input type="date" name="date" required /></label>
      <p>We’ll email you once, three days before expiry or as soon as possible if it’s closer.</p></>}
      <button className="button secondary" name="action" value={care.reminder?'cancel':'expiry'}>{care.reminder?'Cancel reminder':'Email me a reminder'}</button>
    </Form>
    <h3>Warranty &amp; replacements</h3>
    <p>{care.warranty||'Support reviews requests against the terms of your purchase.'}</p>
    {care.case ? <div><strong>{care.case.state}</strong><p>{care.case.reply}</p></div> :
    <Form className="fields" action={action} csrf={context.csrf_token}>
      <label>Describe the problem without passwords or activation codes<textarea name="issue" minLength={8} maxLength={800} required /></label>
      <button className="button secondary" name="action" value="case">Request a replacement</button></Form>}
    <a className="text-link" href="/help">Contact support</a>
  </section>;
}

export function Library({compare,options,products,recent,alerts,cases,context:c}) {
  const grid=items=><div className="bento-grid">{items.map(p=><Tile key={p.id} product={p}/>)}</div>;
  return <div className="wrap page plan-tools">
    <Heading title={compare?'Compare plans':'Saved & recent'}>{compare?'Choose up to four plans to compare.':'Your wishlist, viewing history and purchase support.'}</Heading>
    {compare ? <>
      <form className="card plan-tools" action="/compare">
        <div className="compare-grid">{[0,1,2,3].map(i=><label key={i}>Plan {i+1}<select name="id" defaultValue={products[i]?.id||''}>
          <option value="">Select a plan</option>{options.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label>)}</div>
        <button className="button primary">Compare selected plans</button>
      </form>
      <div className="compare-grid">{products.map(p=><section key={p.id} className="card plan-tools">
        <h2>{p.name}</h2><strong>{money(p.price)} USDT<Estimate amount={p.price} rate={p.ngn}/></strong>
        <p>{p.term||'See plan terms'} · {p.available?'Available':'Sold out'}</p>
        <p>{p.group}</p><p>{p.warranty||'Ask support about warranty terms.'}</p>
        <Action href={p.public_path}>View plan</Action></section>)}</div>
    </> : <>
      <h2>Wishlist</h2>{products.length?grid(products):<p>{c.account?'Save plans from their product pages.':<a href="/login">Sign in to use your wishlist</a>}</p>}
      <h2>Recently viewed on this device</h2>{recent.length?<>{grid(recent)}<button className="text-link" onClick={()=>{document.cookie='recent_plans=; Max-Age=0; Path=/; Secure';location.reload();}}>Clear history</button></>:<p>Products you open will appear here.</p>}
      <h2>Email alerts</h2>{alerts.length?alerts.map(a=><Form key={a.id} className="variant-row" csrf={c.csrf_token} action={path('/alerts/cancel',a.id)}>
        {a.label} · {a.date||'Restock'} <button className="text-link">Cancel</button></Form>):<p>No active alerts.</p>}
      <h2>Replacement requests</h2>{cases.length?cases.map(x=><div className="card" key={x.order}><strong>{x.order} · {x.state}</strong><p>{x.reply}</p></div>):<p>Open a delivered order to request help.</p>}
    </>}
    <div className="button-row"><Action href="/catalogue">Browse products</Action><Action href={compare?'/saved':'/compare'}>{compare?'Saved plans':'Compare plans'}</Action></div>
  </div>;
}
