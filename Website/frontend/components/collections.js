// Use the same buying advice in the page heading and the search preview.
const tips = {
  telegram: 'Compare Telegram Premium gift durations and check which account will receive the gift. Keep sign-in codes and passwords private.',
  surfshark: 'Check the term, device allowance and warranty on each Surfshark VPN listing before choosing a plan.',
  'ai tools': 'Compare the models, message limits and credits included with each AI plan. If you work in a shared workspace, check who owns your projects and what you can export when access ends.',
  streaming: 'Choose a music or video plan that fits your devices. Check the account region, simultaneous streams and download options. For trials, confirm that your account history qualifies.',
  'vpn & privacy': 'Count the phones, computers and tablets you need to connect at the same time. Match the VPN to their operating systems and check the activation deadline before choosing a term.',
  'design & editing': 'For a video or design project, compare export resolution, AI credits and team access. Check whether files stay in your own workspace and save a copy before a team invitation expires.',
  productivity: 'Decide how many people need access and how much storage they use. Check whether you can keep your existing workspace, move files out and renew with the same account.',
  gaming: 'Match the title or credit to your platform, store country and account currency. Check the edition and whether a base game is required before choosing a download or redemption code.',
  'other products': 'Open each listing to see what will be delivered. Check whether you need an existing account, when access starts and whether a redemption deadline applies to your purchase.',
  chatgpt: 'Compare ChatGPT plans by tier, duration and account requirements. Confirm whether you can keep your existing chats and how renewal works. Never share private session data or verification codes.',
  spotify: 'Check whether you can keep your Spotify library and playlists. Compare the plan length, account region and activation method before choosing a music subscription.',
  youtube: 'Compare YouTube tiers for ad-free viewing, background play, downloads and music. Check trial eligibility, Google account region and the redemption window before ordering.',
  capcut: 'Choose a CapCut plan around your editing workload. Compare AI credits, supported devices and team access. Check how to export your videos before the plan ends.',
  nordvpn: 'Check which devices you want to protect with NordVPN. Compare the subscription term with the activation window, then confirm how many devices can connect at once.',
  lovable: 'Estimate the Lovable credits you need for your app. Check when the allowance resets, who owns the workspace and how to keep your code when the plan ends.',
  canva: 'Check whether your Canva designs will live in a personal or team workspace. Compare collaboration options and confirm how to keep copies of your files after access ends.',
  netflix: 'Compare Netflix plans by video quality and simultaneous screens. Check household and country requirements and confirm whether your viewing profile can carry over.',
};

export function collectionCopy({ collection, products, kind }) {
  if (kind === 'category' && collection.toLowerCase() === 'chatgpt') {
    return 'Compare ChatGPT subscription options by price, term and availability. Check each listing for eligibility, activation requirements and replacement conditions before you choose a plan.';
  }
  const examples = products.filter(p => !p.seo_hidden).slice(0, 3).map(p => p.name);
  const intro = tips[collection.toLowerCase()];
  if (typeof intro === 'string') return intro;
  const sample = examples.length ? ' including ' + examples.join(', ') : '';
  return 'Compare ' + collection + ' options' + sample + '. Check which account you need, how to activate your purchase and whether the term begins at checkout or redemption.';
}


// Only use a tier in the heading when it describes the whole comparison.
export function nigeriaSubject(brand, products) {
  if (!brand) return 'Subscription';
  const tier = ['ChatGPT Plus', 'Telegram Premium', 'CapCut Pro', 'Spotify Premium', 'YouTube Premium']
    .find(label => label.toLowerCase().startsWith(brand.toLowerCase() + ' ') &&
      products.length && products.every(p => p.name.toLowerCase().includes(label.toLowerCase())));
  return tier || brand;
}

export function naira(value) {
  return '₦' + Math.round(value).toLocaleString('en-US');
}

export function planMonths(product) {
  const term = /^(\d+) (month|year)s?$/.exec(product.term);
  return term ? Number(term[1]) * (term[2] === 'year' ? 12 : 1) : 0;
}

export function priceFacts({ products, maintenance, estimate_rate: rate }) {
  if (maintenance) return { summary: 'Checkout is currently paused.' };
  const options = products.filter(p => p.available && !p.safety_notice && !p.seo_hidden &&
    p.price > 0 && p.min > 0).sort((a,b) => a.price * a.min - b.price * b.min);
  const first = options[0];
  if (!first) return { summary: products.some(p => p.safety_notice)
    ? 'Check the activation warning before choosing a plan. Never share private session data.'
    : 'All listed plans are currently sold out.' };
  const total = first.price * first.min;
  const amount = total.toLocaleString('en-US', {minimumFractionDigits:2, maximumFractionDigits:6}) + ' USD' + (rate ? ' (about ' + naira(total * rate) + ')' : '');
  const summary = first.name + ' costs ' + amount + (first.min > 1 ? ' for ' + first.min + ' units' : '') + ' at Stock Markky.';
  const comparable = options.filter(p => p.min === 1 && planMonths(p));
  const monthly = p => p.price / planMonths(p);
  const best = new Set(comparable.map(planMonths)).size > 1 &&
    comparable.sort((a,b) => monthly(a) - monthly(b))[0];
  return { first, summary, best, monthly: best && monthly(best) };
}
