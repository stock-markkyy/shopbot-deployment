import { money } from './ui';
import { collectionCopy, nigeriaSubject, priceFacts } from './collections.js';


const site = 'https://stockmarkky.com';
const shorten = text => {
  const value = String(text || '').replace(/\s+/g, ' ').trim();
  return value.length <= 160 ? value : value.slice(0, 156).replace(/\s+\S*$/, '') + '…';
};

// Digital delivery has no shipping charge or transit delay. Only publish
// handling times backed by an estimate on the product page.
function nigeriaDelivery(minutes) {
  const days = maxValue => ({ '@type': 'QuantitativeValue', minValue: 0, maxValue, unitCode: 'DAY' });
  return {
    '@type': 'OfferShippingDetails',
    shippingDestination: { '@type': 'DefinedRegion', addressCountry: 'NG' },
    shippingRate: { '@type': 'MonetaryAmount', value: 0, currency: 'USD' },
    deliveryTime: { '@type': 'ShippingDeliveryTime',
      transitTime: days(0),
      businessDays: { '@type': 'OpeningHoursSpecification',
        dayOfWeek: ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']
          .map(day => 'https://schema.org/' + day) },
      handlingTime: days(Number.isInteger(minutes) && minutes > 0 ? Math.ceil(minutes / 1440) : 0) },
  };
}

// The store fixes USD prices at one dollar per USDT of settlement.
// Google needs the minimum purchasable total shown before quantity edits.
function listingEntity(p, reviews, details, org, paused) {
  if (p.safety_notice || p.seo_hidden) return { '@type': 'WebPage', ...details };
  const ratings = reviews.map(r => Number(r.rating)).filter(n => Number.isInteger(n) && n >= 1 && n <= 5);
  const minimum = p.min || 1;
  const price = money(p.price * minimum);
  const canQuote = Number(price) > 0 && /^\d+\.\d{2,6}$/.test(price);
  if (!canQuote && !ratings.length) return { '@type': 'ItemPage', ...details, publisher: org };
  const inStock = p.available && !paused;
  return { '@type': 'Product', ...details, sku: p.id, category: p.group,
    ...(p.brand_name && { brand: { '@type': 'Brand', name: p.brand_name } }),
    ...(canQuote && { offers: {
      '@type': 'Offer', url: details.url, price, priceCurrency: 'USD', seller: org,
      hasMerchantReturnPolicy: {
        '@type': 'MerchantReturnPolicy', applicableCountry: 'NG',
        returnPolicyCategory: 'https://schema.org/MerchantReturnNotPermitted',
      },
      availability: 'https://schema.org/' + (inStock ? 'InStock' : 'OutOfStock'),
      shippingDetails: nigeriaDelivery(p.delivery_minutes),
      ...(minimum > 1 && { eligibleQuantity: { '@type': 'QuantitativeValue', minValue: minimum } }),
    } }),
    ...(ratings.length && { aggregateRating: { '@type': 'AggregateRating', ratingCount: ratings.length,
      ratingValue: Number((ratings.reduce((a, b) => a + b, 0) / ratings.length).toFixed(2)) } }),
  };
}

export function metadata(view, data, name, fallback, filtered, reviewProfile, signedIn = false) {
  const org = { '@id': site + '/#organization' };
  const website = { '@id': site + '/#website' };
  const identity = { name, url: site + '/', ...(name === 'Stock Markky' && { alternateName: ['Stockmarkky', 'stockmarkky.com'] }) };
  // Warranty coverage varies by plan. Link to the published process at store level.
  const summary = 'Stockmarkky.com is the online store for ' + name + '. Compare AI tools, streaming plans, design software and VPN subscriptions for digital delivery.';
  const contact = data.support_email ? { email: data.support_email } : {};
  const merchant = { '@type': 'OnlineStore', ...org, ...identity, mainEntityOfPage: site + '/about',
    ...(reviewProfile === 'https://www.trustpilot.com/review/stockmarkky.com' && { sameAs: [reviewProfile] }),
    description: summary, logo: site + '/assets/cart-motion.svg', ...contact,
    contactPoint: { '@type': 'ContactPoint', contactType: 'customer support', url: site + '/help#support-contact', ...contact },
    hasMerchantReturnPolicy: { '@type': 'MerchantReturnPolicy', merchantReturnLink: site + '/about#returns' } };
  const home = [name, '/'];
  const shop = ['Shop', '/catalogue'];
  let title = fallback, path, description, image, entity, crumbs = [home];
  let hidden = false;
  switch (view) {
    case 'index':
      path = '/';
      title = name + ' | Digital subscriptions worldwide';
      description = summary;
      entity = merchant;
      break;
    case 'about':
      path = '/about';
      title = 'About ' + name + ' | Digital subscriptions at stockmarkky.com';
      description = name + ' is a digital subscription store at stockmarkky.com. Learn how to compare plans, receive your purchase and get order support.';
      entity = { '@type':'AboutPage', url: site + path, name: title, description, mainEntity: org, isPartOf: website };
      break;
    case 'finder':
      path = '/plan-finder';
      title = data.estimate_rate ? 'Subscription budget calculator in USD and naira' : 'Subscription budget calculator in USD';
      description = 'Find plans within your budget, add up minimum order costs and compare upfront prices with monthly averages on Stock Markky.';
      hidden = signedIn || !data.products.length || data.maintenance;
      break;
    case 'nigeria':
      path = data.region_path;
      title = nigeriaSubject(data.brand, data.products) + ' prices in Nigeria';
      description = data.brand && !signedIn ? shorten(priceFacts(data).summary + ' Check availability, payment options and activation in Nigeria.') :
        'Compare ' + (data.brand || 'digital subscription') + ' plans in Nigeria by term, ' +
        (data.estimate_rate ? 'estimated naira cost, ' : '') + 'USD price and availability. Check payment and activation steps before ordering.';
      if (data.brand) crumbs.push(['Nigeria price guide', '/nigeria']);
      hidden = filtered || !data.products.length;
      break;
    case 'catalogue':
      path = '/catalogue';
      title = 'Software & subscription plans';
      description = 'Browse the ' + name + ' catalog. Filter by category and availability or sort plans by price in USD.';
      hidden = filtered || data.filtered || !!data.sort;
      break;
    case 'collection':
      path = data.collection_path;
      title = data.collection + (data.kind === 'brand' ? ' plans, prices & availability' :
        data.kind === 'subgroup' ? ' plans in ' + data.products[0].group : ' subscriptions & plans');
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
        [p.name, p.group, p.term].filter(Boolean).join(' · ') + '. Check the USD price, availability and digital delivery details on ' + name + '.';
      hidden = p.seo_hidden;
      image = p.image_url || p.preview_image || p.logo_url;
      crumbs.push(shop, [p.group, p.category_path]);
      if (p.subgroup) crumbs.push([p.subgroup, p.subgroup_path]);
      entity = listingEntity(p, data.reviews || [], {
        name: p.name, description: shorten(description), url: site + path,
        ...(image && { image: site + image }),
      }, org, data.maintenance);
      if (entity['@type'] === 'Product') {
        entity['@id'] = site + path + '#product';
        if (data.guide_path) entity.subjectOf = { '@id': site + data.guide_path };
      }
      if (entity['@type'] === 'ItemPage') entity.isPartOf = website;
      break;
    }
    case 'guides': {
      const guide = data.guides[data.article];
      title = guide?.title || 'Software buying guides';
      description = guide?.intro || 'Learn how to compare subscriptions, choose a plan and find your digital purchases.';
      path = guide ? '/blog/' + data.article : '/blog';
      if (!guide) {
        const entries = Object.entries(data.guides);
        entity = { '@type': 'Blog', url: site + path, name: title, description, publisher: org,
          blogPost: entries.map(([slug, post]) => ({ '@type': 'Article', headline: post.title,
            url: site + '/blog/' + slug })) };
      }
      if (guide) {
        crumbs.push(['Buying guides', '/blog']);
        entity = { '@type': 'Article', '@id': site + path, headline: title, url: site + path, description, author: org, publisher: org,
          ...(guide.product_path && { about: { '@id': site + guide.product_path + '#product' } }) };
      }
      break;
    }
    case 'help':
      path = '/help';
      title = 'Help with accounts, payments and orders';
      description = 'Get help with your ' + name + ' purchase, store wallet, sign-in or digital delivery. Find the store’s current support details.';
      entity = { '@type': 'ContactPage', url: site + path, name: title, description, about: org, isPartOf: website };
      break;
    default:
      return { title: fallback + ' · ' + name, hidden: true };
  }
  const graph = entity ? [entity] : [];
  if (path !== '/') graph.push(merchant);
  if (['index', 'about', 'help', 'product'].includes(view)) graph.push({ '@type': 'WebSite', ...website, ...identity, publisher: org });
  if (view === 'index') graph.push({ '@type': 'WebPage', url: site + '/', name: title, about: org, isPartOf: website });
  if (!hidden && ['catalogue','collection','nigeria','finder'].includes(view)) {
    const items = data.products.filter(p => !p.seo_hidden && p.public_path);
    if (items.length) graph.push({ '@type': 'CollectionPage', url: site + path, name: title, publisher: org,
      mainEntity: { '@type':'ItemList', itemListElement:items.map((p,i) =>
      ({ '@type':'ListItem', position:i+1, name:p.name, url:site+p.public_path })) } });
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
