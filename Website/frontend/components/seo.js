const site = 'https://stockmarkky.com';
const shorten = text => {
  const value = String(text || '').replace(/\s+/g, ' ').trim();
  return value.length <= 160 ? value : value.slice(0, 156).replace(/\s+\S*$/, '') + '…';
};

export function metadata(view, data, name, fallback, filtered) {
  const home = [name, '/'];
  const shop = ['Shop', '/catalogue'];
  let title = fallback, path, description, image, entity, crumbs = [home];
  let hidden = false;
  switch (view) {
    case 'index':
      path = '/';
      title = 'Software & digital subscriptions';
      description = 'Explore digital subscriptions and software on ' + name + '. Compare plan lengths, USDT prices and availability, then find your delivery in Orders.';
      entity = { '@type': 'Organization', name, url: site + '/', logo: site + '/assets/cart-motion.svg' };
      break;
    case 'catalogue':
      path = '/catalogue';
      title = 'Software & subscription plans';
      description = 'Browse the ' + name + ' catalog. Filter by category and availability or sort plans by price in USDT.';
      hidden = filtered || data.filtered || !!data.sort;
      break;
    case 'collection':
      path = data.collection_path;
      title = data.collection + ' subscriptions & plans';
      description = 'Explore ' + data.collection + ' on ' + name + '. Compare pricing, plan duration and current stock before choosing a subscription.';
      hidden = !data.products.some(p => !p.seo_hidden);
      crumbs.push(shop);
      break;
    case 'product': {
      const p = data.product;
      path = p.public_path;
      title = p.seo_title || p.name;
      description = p.seo_description || p.description || p.plan_details ||
        [p.name, p.group, p.term].filter(Boolean).join(' · ') + '. Check the USDT price, availability and digital delivery details on ' + name + '.';
      hidden = p.seo_hidden;
      image = p.image_url || p.logo_url;
      crumbs.push(shop, [p.group, p.category_path]);
      // The shop displays USDT and account-specific prices. Never substitute USD.
      entity = { '@type': 'Product', name: p.name, sku: p.id, category: p.group,
        description: shorten(description), url: site + path,
        ...(image && { image: site + image }),
        ...(p.brand_name && { brand: { '@type': 'Brand', name: p.brand_name } }) };
      const variants = (data.variants || []).filter(v => !v.seo_hidden);
      if (variants.length > 1) {
        entity.isVariantOf = {
          '@type':'ProductGroup', name:p.family, productGroupID:p.family,
          hasVariant:variants.map(v => ({ '@type':'Product', name:v.name, sku:v.id, url:site+v.public_path }))
        };
      }
      break;
    }
    case 'guides': {
      const guide = data.guides[data.article];
      title = guide?.title || 'Software buying guides';
      description = guide?.intro || 'Learn how to compare subscriptions, choose a plan and find your digital purchases.';
      path = guide ? '/blog/' + data.article : '/blog';
      if (guide) {
        crumbs.push(['Buying guides', '/blog']);
        entity = { '@type': 'Article', headline: title, url: site + path, description, author: { '@type': 'Organization', name, url: site + '/' } };
      }
      break;
    }
    case 'help':
      path = '/help';
      title = 'Help with accounts, payments and orders';
      description = 'Find answers about sign-in, wallet deposits, checkout and digital delivery. Contact ' + name + ' by Telegram or email.';
      break;
    default:
      return { title: fallback + ' · ' + name, hidden: true };
  }
  const graph = entity ? [entity] : [];
  if (!hidden && ['catalogue','collection'].includes(view)) {
    const items = data.products.filter(p => !p.seo_hidden && p.public_path);
    if (items.length) graph.push({ '@type':'ItemList', itemListElement:items.map((p,i) =>
      ({ '@type':'ListItem', position:i+1, name:p.name, url:site+p.public_path })) });
  }
  if (path !== '/') {
    crumbs.push([title, path]);
    graph.push({ '@type': 'BreadcrumbList', itemListElement: crumbs.map(([label, route], i) =>
      ({ '@type': 'ListItem', position: i + 1, name: label, item: site + route })) });
  }
  return { title: title + ' · ' + name, description: shorten(description), canonical: site + path,
    image: image ? site + image : null, hidden: Boolean(hidden),
    json: JSON.stringify({ '@context': 'https://schema.org', '@graph': graph }).replace(/</g, '\\u003c') };
}
