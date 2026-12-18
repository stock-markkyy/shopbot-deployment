import { collectionCopy } from './collections';
import { money } from './ui';

const site = 'https://stockmarkky.com';
const shorten = text => {
  const value = String(text || '').replace(/\s+/g, ' ').trim();
  return value.length <= 160 ? value : value.slice(0, 156).replace(/\s+\S*$/, '') + '…';
};

// Use the unit price visible on this page. USDT is a crypto ticker, not USD.
function offer(product, paused, seller) {
  const price = money(product.price);
  if (product.safety_notice || !(Number(price) > 0)) return null;
  return {
    '@type': 'Offer', url: site + product.public_path, price, priceCurrency: 'USDT', seller,
    availability: 'https://schema.org/' + (paused ? 'OutOfStock' : product.delivery_minutes ? 'BackOrder' : product.available ? 'InStock' : 'OutOfStock'),
    ...(product.min > 1 && { eligibleQuantity: { '@type': 'QuantitativeValue', minValue: product.min } }),
  };
}

export function metadata(view, data, name, fallback, filtered) {
  const org = { '@id': site + '/#organization' };
  const website = { '@id': site + '/#website' };
  const identity = { name, url: site + '/', ...(name === 'Stock Markky' && { alternateName: ['Stockmarkky', 'stockmarkky.com'] }) };
  const home = [name, '/'];
  const shop = ['Shop', '/catalogue'];
  let title = fallback, path, description, image, entity, crumbs = [home];
  let hidden = false;
  switch (view) {
    case 'index':
      path = '/';
      title = name + ' · Software & digital subscriptions';
      description = name + ' is an online store for AI tools, design software, streaming and VPN subscriptions. Compare prices in USDT, check stock and find your digital orders.';
      entity = { '@type': 'Organization', ...org, ...identity, description: shorten(description),
        logo: site + '/assets/cart-motion.svg', contactPoint: { '@type': 'ContactPoint', contactType: 'customer support', url: site + '/help#support-contact' } };
      break;
    case 'about':
      path = '/about';
      title = 'About ' + name;
      description = 'Learn what ' + name + ' sells, how to compare digital subscriptions, where to find your delivery and how to contact store support.';
      entity = { '@type':'AboutPage', url: site + path, name: title, description, mainEntity: org, isPartOf: website };
      break;
    case 'catalogue':
      path = '/catalogue';
      title = 'Software & subscription plans';
      description = 'Browse the ' + name + ' catalog. Filter by category and availability or sort plans by price in USDT.';
      hidden = filtered || data.filtered || !!data.sort;
      break;
    case 'collection':
      path = data.collection_path;
      title = data.collection + (data.kind === 'brand' ? ' plans & activation' : ' subscriptions & plans');
      description = data.collection + ' on ' + name + '. ' + collectionCopy(data);
      hidden = !data.products.some(p => !p.seo_hidden);
      crumbs.push(shop);
      if (data.kind === 'subgroup') crumbs.push([data.products[0].group, data.products[0].category_path]);
      break;
    case 'product': {
      const p = data.product;
      path = p.public_path;
      title = p.seo_title || p.name;
      description = p.seo_description || p.description || p.plan_details ||
        [p.name, p.group, p.term].filter(Boolean).join(' · ') + '. Check the USDT price, availability and digital delivery details on ' + name + '.';
      hidden = p.seo_hidden;
      image = p.image_url || p.preview_image || p.logo_url;
      crumbs.push(shop, [p.group, p.category_path]);
      if (p.subgroup) crumbs.push([p.subgroup, p.subgroup_path]);
      const seller = { ...org, '@type': 'Organization', name, url: site + '/' };
      const offers = offer(p, data.maintenance, seller);
      if (!offers) {
        // Safety notices have no checkout and must not be advertised as offers.
        entity = { '@type': 'WebPage', name: title, url: site + path, description: shorten(description) };
        break;
      }
      entity = { '@type': 'Product', offers, name: p.name, sku: p.id, category: p.group,
        description: shorten(description), url: site + path,
        ...(image && { image: site + image }),
        ...(p.brand_name && { brand: { '@type': 'Brand', name: p.brand_name } }) };
      const variants = (data.variants || []).filter(v => !v.seo_hidden);
      if (variants.length > 1) {
        entity['@id'] = site + path + '#product';
        entity.isVariantOf = {
          '@type':'ProductGroup', name:p.family, productGroupID:p.family,
          hasVariant:variants.map(v => ({ '@id':site+v.public_path+'#product' }))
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
  if (view === 'index') graph.push({ '@type': 'WebSite', ...website, ...identity, publisher: org });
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
  return { title: ['index', 'about'].includes(view) ? title : title + ' · ' + name, description: shorten(description), canonical: site + path,
    image: image ? site + image : null, hidden: Boolean(hidden),
    json: JSON.stringify({ '@context': 'https://schema.org', '@graph': graph }).replace(/</g, '\\u003c') };
}
