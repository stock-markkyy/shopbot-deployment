const normalize = value => String(value).toLowerCase().replace(/[^a-z0-9]/g, "");
const isObject = value => value !== null && typeof value === "object" && !Array.isArray(value);
const usableKey = key => /^[A-Za-z0-9_-]+$/.test(key);
const textValue = value => typeof value === "string" && value.trim() !== "";
const idValue = value => textValue(value) || Number.isInteger(value);
const countValue = value => (Number.isInteger(value) && value >= 0) || (textValue(value) && /^[0-9]+$/.test(value));
const first = array => array[0];

const productIds = ["productId", "skuId", "sku", "itemId", "productCode", "id", "code"];
const productNames = ["productName", "name", "title"];
const stockNames = ["availableStock", "stockCount", "availableQuantity", "quantityAvailable", "stockQuantity", "inStockQuantity", "available", "stock", "inventory"];
const references = ["externalOrderId", "clientOrderId", "merchantOrderId", "merchantReference", "orderReference", "externalReference", "clientReference", "reference", "requestId", "idempotencyKey"];
const deliveryLists = ["deliveredItems", "deliveryItems", "deliveredAccounts", "deliveries", "credentials", "codes", "items", "accounts", "lines", "delivery"];
const deliveryValues = ["licenseKey", "activationLink", "couponCode", "voucherCode", "redeemCode", "deliveryCode", "code", "link", "content", "raw", "item"];
const catalogueRoutes = new Set(["products", "listProducts", "getProducts", "catalogue", "catalog", "inventory", "listCatalog", "items"].map(normalize));
const orderRoutes = new Set(["order", "orders", "purchase", "purchases", "buy", "createOrder", "placeOrder", "createPurchase"].map(normalize));
const credentialParams = new Set(["key", "apikey", "token", "accesstoken", "authtoken", "authorization", "secret", "clientsecret", "signature", "password"]);

function fieldEntries(value, path = "", depth = 0) {
  if (!isObject(value) || depth >= 5) return [];
  return Object.entries(value).slice(0, 70).flatMap(([key, item]) => {
    if (!usableKey(key)) return [];
    const field = path ? path + "." + key : key;
    return [{ key: normalize(key), path: field, value: item }, ...fieldEntries(item, field, depth + 1)];
  });
}

function matchField(entries, aliases, predicate = () => true) {
  for (const alias of aliases.map(normalize)) {
    const matches = entries.filter(entry => entry.key === alias && predicate(entry.value));
    if (matches.length) {
      const shallowest = Math.min(...matches.map(entry => entry.path.split(".").length));
      const nearest = matches.filter(entry => entry.path.split(".").length === shallowest);
      return nearest.length === 1 ? first(nearest) : undefined;
    }
  }
  return undefined;
}

function productFields(product) {
  const entries = fieldEntries(product);
  const nestedStock = entries.filter(entry => /(?:^|\.)(?:stock|inventory|availability)\.(?:count|quantity)$/i.test(entry.path));
  return {
    product_id_path: matchField(entries, productIds, idValue)?.path,
    product_name_path: matchField(entries, productNames, textValue)?.path,
    stock_path: (matchField(entries, stockNames, countValue) || matchField(nestedStock, ["count", "quantity"], countValue))?.path,
    price_path: matchField(entries, ["wholesalePrice", "yourPrice", "unitPrice", "price", "cost"], value => idValue(value) || typeof value === "number")?.path,
    currency_path: matchField(entries, ["currency", "currencyCode"], textValue)?.path,
  };
}

function catalogueGuess(body) {
  if (Array.isArray(body)) return { products_path: "$", ...productFields(first(body)) };
  const arrays = fieldEntries(body).filter(field => Array.isArray(field.value));
  const likely = arrays.filter(field => {
    const shape = productFields(first(field.value));
    return shape.product_id_path && shape.product_name_path;
  });
  const chosen = likely.length === 1 ? first(likely) :
    matchField(likely.length ? likely : arrays, ["products", "catalogue", "catalog", "inventory", "items"]);
  return chosen ? { products_path: chosen.path, ...productFields(first(chosen.value)) } : {};
}

function deliveryMapping(value) {
  const item = Array.isArray(value) ? first(value) : value;
  if (textValue(item)) return "";
  const fields = fieldEntries(item);
  const email = matchField(fields, ["email", "username", "login", "user"], textValue);
  const password = matchField(fields, ["password", "pass"], textValue);
  if (email && password) return email.path + "," + password.path;
  return matchField(fields, deliveryValues, textValue)?.path;
}

function orderResponseGuess(body) {
  const fields = fieldEntries(body);
  const delivery = Array.isArray(body) ? { path: "$", value: body } :
    matchField(fields, deliveryLists, value => deliveryMapping(value) !== undefined) ||
    matchField(fields, deliveryValues.filter(key => key !== "code"), textValue);
  const marker = matchField(fields, ["ok", "success"], value => value === true) ||
    matchField(fields, ["status", "orderStatus"], value => ["completed", "delivered", "fulfilled", "success"].includes(normalize(value)));
  return {
    delivery_path: delivery && deliveryMapping(delivery.value) !== undefined ? delivery.path : undefined,
    delivery_fields: delivery ? deliveryMapping(delivery.value) : undefined,
    success_path: marker?.path,
    success_value: marker ? JSON.stringify(marker.value) : undefined,
    returned_reference_path: matchField(fields, references, textValue)?.path,
    order_code_path: matchField(fields, ["orderCode", "supplierOrderId", "orderId"], idValue)?.path,
  };
}

function resolve(doc, value, depth = 0) {
  if (!isObject(value) || !value.$ref) return value;
  if (depth >= 6 || typeof value.$ref !== "string" || !value.$ref.startsWith("#/")) return undefined;
  const keys = value.$ref.slice(2).split("/").map(key => key.replace(/~1/g, "/").replace(/~0/g, "~"));
  let referenced = doc;
  for (const key of keys) {
    if (!isObject(referenced) || !Object.hasOwn(referenced, key)) return undefined;
    referenced = referenced[key];
  }
  return resolve(doc, referenced, depth + 1);
}

function schemaExample(doc, schema, depth = 0) {
  if (depth >= 6) return undefined;
  const value = resolve(doc, schema);
  if (!isObject(value)) return undefined;
  if (value.example !== undefined) return value.example;
  if (value.default !== undefined) return value.default;
  if (value.const !== undefined) return value.const;
  if (value.enum?.length === 1) return first(value.enum);
  if (value.properties) {
    return Object.fromEntries(Object.entries(value.properties).slice(0, 70).map(
      ([key, field]) => [key, schemaExample(doc, field, depth + 1)],
    ));
  }
  if (value.type === "array") return [schemaExample(doc, value.items, depth + 1)];
  if (value.type === "integer" || value.type === "number") return 0;
  if (value.type === "boolean") return true;
  if (value.type === "string") return "sample";
  return undefined;
}

function jsonContent(doc, block) {
  const content = resolve(doc, block)?.content;
  if (!isObject(content)) return undefined;
  const type = Object.keys(content).find(key => key === "application/json" || /^application\/[a-z0-9.+-]+\+json$/i.test(key));
  return type ? content[type] : undefined;
}

function responseExample(doc, operation) {
  if (!operation) return undefined;
  for (const code of ["200", "201", "2XX"]) {
    const content = jsonContent(doc, operation.responses?.[code]);
    if (!content) continue;
    if (content.example !== undefined) return content.example;
    const examples = Object.values(content.examples || {});
    if (examples.length === 1) {
      const example = resolve(doc, first(examples));
      if (example?.value !== undefined) return example.value;
    }
    return schemaExample(doc, content.schema);
  }
  return undefined;
}

function chooseOperation(doc, method, routeNames) {
  const candidates = [];
  for (const [path, raw] of Object.entries(doc?.paths || {})) {
    if (!path.startsWith("/") || /[{}]/.test(path)) continue;
    const item = resolve(doc, raw);
    const operation = item?.[method];
    if (!isObject(operation)) continue;
    const leaf = normalize(path.split("/").filter(Boolean).at(-1));
    if (routeNames.has(leaf) || routeNames.has(normalize(operation.operationId || ""))) {
      candidates.push({ path, item, operation });
    }
  }
  return candidates.length === 1 ? first(candidates) : undefined;
}

function operationRoute(doc, entry) {
  if (!entry) return {};
  const { operation, item, path } = entry;
  const servers = operation.servers || item.servers || doc.servers || [];
  const server = servers.length === 1 ? first(servers)?.url : undefined;
  if (servers.length > 1 || (server && /[{}]/.test(server))) return {};
  const params = new URLSearchParams();
  let requiredParameterMissing = false;
  for (const ref of [...(item.parameters || []), ...(operation.parameters || [])]) {
    const parameter = resolve(doc, ref);
    if (parameter?.in !== "query" || !parameter.required || credentialParams.has(normalize(parameter.name))) continue;
    const setting = resolve(doc, parameter.schema);
    const value = setting?.const ?? setting?.default ?? (setting?.enum?.length === 1 ? setting.enum[0] : undefined);
    if (["string", "number", "boolean"].includes(typeof value)) params.set(parameter.name, String(value));
    else requiredParameterMissing = true;
  }
  let origin, prefix = "";
  if (server) {
    try {
      const parsed = new URL(server);
      if (parsed.protocol !== "https:" || parsed.username || parsed.password || parsed.search || parsed.hash) return {};
      origin = parsed.origin;
      prefix = parsed.pathname.replace(/\/$/, "");
    } catch {
      if (!server.startsWith("/") || server.startsWith("//") || /[?#]/.test(server)) return {};
      prefix = server.replace(/\/$/, "");
    }
  }
  const route = prefix + path + (params.size ? "?" + params : "");
  return { origin, route: requiredParameterMissing ? undefined : route };
}

function authGuess(doc, entry) {
  const definitions = doc?.components?.securitySchemes || {};
  const security = entry?.operation?.security ?? doc?.security;
  if (!Array.isArray(security)) return undefined;
  if (!security.length) return { mode: "none" };
  for (const requirement of security) {
    const keys = Object.keys(requirement || {});
    if (!keys.length) return { mode: "none" };
    if (keys.length !== 1) continue;
    const definition = resolve(doc, definitions[first(keys)]);
    if (definition?.type === "http" && definition.scheme?.toLowerCase() === "bearer") return { mode: "bearer" };
    if (definition?.type === "apiKey" && ["header", "query"].includes(definition.in) && textValue(definition.name)) {
      return { mode: definition.in, name: definition.name };
    }
  }
  return { unsupported: true };
}

function orderRequestGuess(doc, entry, example) {
  const content = jsonContent(doc, entry?.operation?.requestBody);
  const schema = resolve(doc, content?.schema);
  const sample = example ?? content?.example;
  const properties = isObject(sample) ? Object.entries(sample).map(([path, value]) => ({
    path, key: normalize(path), value: { type: Number.isInteger(value) ? "integer" : typeof value },
  })) : Object.entries(schema?.properties || {}).map(([path, value]) => ({ path, key: normalize(path), value: resolve(doc, value) }));
  const product = matchField(properties, productIds);
  const quantity = matchField(properties, ["quantity", "qty", "count", "units"]);
  const reference = matchField(properties, references);
  const headers = [...(entry?.item?.parameters || []), ...(entry?.operation?.parameters || [])]
    .map(ref => resolve(doc, ref)).filter(parameter => parameter?.in === "header" && parameter.name)
    .map(parameter => ({path: parameter.name, key: normalize(parameter.name), value: parameter}));
  const header = matchField(headers, ["Idempotency-Key", "X-Idempotency-Key", "X-External-Order-Id", "X-Client-Order-Id"]);
  const requiredExtras = Array.isArray(schema?.required) ? schema.required.filter(key =>
    textValue(key) && ![product?.path, quantity?.path, reference?.path].includes(key),
  ) : [];
  return {
    fields: {
      order_product_field: product?.path,
      product_id_type: product && (product.value?.type === "integer" ? "integer" : "text"),
      order_quantity_field: quantity?.path,
      order_reference_field: reference?.path || header?.path,
      reference_location: reference ? "body" : header ? "header" : undefined,
    },
    requiredExtras,
  };
}

function documentedRoutes(instructions) {
  const catalogue = new Map();
  const orders = new Map();
  const expression = /(?:^|[\s`])\b(GET|POST)\b\s*:?\s*`?(https:\/\/[^\s`<>"')]+|\/[^\s`<>"')]+)/gi;
  for (const [, method, raw] of instructions.matchAll(expression)) {
    try {
      const parsed = new URL(raw, "https://relative.invalid");
      if (parsed.protocol !== "https:" || parsed.username || parsed.password || parsed.hash || /[{}]/.test(raw)) continue;
      const isCatalogue = method.toUpperCase() === "GET";
      const names = isCatalogue ? catalogueRoutes : orderRoutes;
      const path = normalize(parsed.pathname.split("/").filter(Boolean).at(-1));
      if (!names.has(path) && !names.has(normalize(parsed.searchParams.get("action") || ""))) continue;
      for (const key of [...parsed.searchParams.keys()]) {
        if (credentialParams.has(normalize(key))) parsed.searchParams.delete(key);
      }
      const candidate = {route: parsed.pathname + parsed.search, origin: raw.startsWith("/") ? undefined : parsed.origin};
      (isCatalogue ? catalogue : orders).set(raw, candidate);
    } catch {
      // Leave malformed or ambiguous instructions for the owner to review.
    }
  }
  const bearer = /\bauthorization\s*:\s*bearer\b|\bbearer token\b/i.test(instructions);
  const header = instructions.match(/\b(X-API-Key)\s*:/i)?.[1];
  return {
    catalogue: catalogue.size === 1 ? first([...catalogue.values()]) : {},
    order: orders.size === 1 ? first([...orders.values()]) : {},
    auth: bearer ? {mode: "bearer"} : header ? {mode: "header", name: header} : undefined,
  };
}

export function buildDraft(doc, catalogue, order, orderRequest, instructions = "") {
  const catalogueOperation = chooseOperation(doc, "get", catalogueRoutes);
  const orderOperation = chooseOperation(doc, "post", orderRoutes);
  const documented = documentedRoutes(instructions);
  const catalogueRoute = catalogueOperation ? operationRoute(doc, catalogueOperation) : documented.catalogue;
  const orderRoute = orderOperation ? operationRoute(doc, orderOperation) : documented.order;
  const sameOrigin = !catalogueRoute.origin || !orderRoute.origin || catalogueRoute.origin === orderRoute.origin;
  const authCatalogue = authGuess(doc, catalogueOperation);
  const authOrder = authGuess(doc, orderOperation);
  const compatibleAuth = !authCatalogue || !authOrder || authCatalogue.mode === "none" || authOrder.mode === "none" ||
    (authCatalogue.mode === authOrder.mode && authCatalogue.name === authOrder.name);
  const auth = compatibleAuth ? (authOrder?.mode && authOrder.mode !== "none" ? authOrder : authCatalogue || authOrder || documented.auth) : undefined;
  const requestMapping = orderRequestGuess(doc, orderOperation, orderRequest);
  const notices = [];
  if (!sameOrigin) notices.push("The documented catalogue and order URLs use different domains. Check the vendor routes.");
  if (!compatibleAuth || authCatalogue?.unsupported || authOrder?.unsupported) {
    notices.push("Check the vendor’s authentication instructions. The documented authentication could not be determined as a single supported method.");
  }
  if (requestMapping.requiredExtras.length) {
    notices.push("The order API needs additional fields (" + requestMapping.requiredExtras.join(", ") + "). This draft can preview the catalogue, but those order fields need a supplier-specific adapter.");
  }
  return {
    base: catalogueRoute.origin || orderRoute.origin,
    alias: textValue(doc?.info?.title) ? doc.info.title : undefined,
    wantsOrder: sameOrigin && !requestMapping.requiredExtras.length && Boolean(orderOperation || orderRoute.route || order !== undefined || orderRequest !== undefined),
    fields: {
      catalogue_route: catalogueRoute.route,
      order_route: sameOrigin ? orderRoute.route : undefined,
      ...(auth?.mode ? {auth_mode: auth.mode, auth_name: auth.name} : {}),
      ...catalogueGuess(catalogue ?? responseExample(doc, catalogueOperation?.operation)),
      ...requestMapping.fields,
      ...orderResponseGuess(order ?? responseExample(doc, orderOperation?.operation)),
    },
    notices,
  };
}

function readExample(form, name, label) {
  const text = form.querySelector('[data-vendor-example="' + name + '"]').value.trim();
  if (!text) return undefined;
  if (text.length > 400000) throw new Error(label + " is too large. Paste the relevant JSON section.");
  try {
    return JSON.parse(text);
  } catch {
    throw new Error(label + " must be valid JSON.");
  }
}

function bindBuilder(form) {
  const input = name => form.elements.namedItem(name);
  const get = name => input(name)?.value.trim() || "";
  const custom = name => get("custom_" + name);
  const feedback = form.querySelector("[data-vendor-feedback]");
  const panel = form.querySelector("[data-vendor-custom]");
  const review = form.querySelector("[data-vendor-mapping]");
  const orderPanel = form.querySelector("[data-vendor-order]");
  const mapped = () => custom("order_format") === "mapped-json";
  let notices = [];
  const editedFields = new Set();
  form.addEventListener("change", event => {
    if (event.target.name) editedFields.add(event.target.name);
  });

  function missingFields() {
    const missing = [[get("alias"), "Vendor name"], [get("base_url"), "HTTPS base URL"]];
    for (const [key, label] of [
      ["catalogue_route", "Catalogue GET route"], ["products_path", "Path to the product list"],
      ["product_id_path", "Product ID field"], ["product_name_path", "Product name field"], ["stock_path", "Numeric available stock field"],
    ]) missing.push([custom(key), label]);
    if ((custom("auth_mode") !== "none" || (custom("order_format") && !mapped())) && !form.hasAttribute("data-vendor-saved-key")) {
      missing.push([get("api_key"), "Vendor API key"]);
    }
    if (mapped()) {
      for (const [key, label] of [
        ["order_route", "Purchase POST route"], ["order_product_field", "Order product ID request field"],
        ["order_quantity_field", "Order quantity request field"], ["order_reference_field", "Order reference body field or header"],
        ["delivery_path", "Successful order delivery path"],
      ]) missing.push([custom(key), label]);
      if (custom("success_path")) missing.push([custom("success_value"), "Expected success value"]);
      if (custom("success_value")) missing.push([custom("success_path"), "Success response field"]);
    }
    return missing.filter(([value]) => !value).map(([, label]) => label);
  }

  function report(prefix = "") {
    const missing = missingFields();
    feedback.replaceChildren();
    for (const message of [prefix, ...notices].filter(Boolean)) {
      const paragraph = document.createElement("p");
      paragraph.textContent = message;
      feedback.append(paragraph);
    }
    if (missing.length) {
      const heading = document.createElement("p");
      heading.textContent = "Still needed from your supplier’s docs or account";
      const list = document.createElement("ul");
      for (const label of missing) {
        const row = document.createElement("li");
        row.textContent = label;
        list.append(row);
      }
      feedback.append(heading, list);
    }
    return missing;
  }

  function fillIfEmpty(name, value) {
    const field = input(name);
    if (field && !get(name) && value !== undefined && value !== null) field.value = value;
  }

  form.querySelector("[data-vendor-build]").addEventListener("click", () => {
    try {
      const rawDocs = form.querySelector('[data-vendor-example="definition"]').value.trim();
      if (rawDocs.length > 400000) throw new Error("API docs are too large. Paste the relevant section.");
      const isOpenApi = rawDocs.startsWith("{") || rawDocs.startsWith("[");
      const definition = isOpenApi ? readExample(form, "definition", "OpenAPI definition") : undefined;
      const catalogue = readExample(form, "catalogue", "Catalogue example");
      const orderRequest = readExample(form, "order-request", "Order request example");
      const order = readExample(form, "order", "Successful order example");
      if (!rawDocs && [catalogue, orderRequest, order].every(value => value === undefined)) {
        throw new Error("Paste API documentation or a JSON example.");
      }
      if (definition !== undefined && !isObject(definition?.paths)) throw new Error("The OpenAPI definition needs a paths object.");
      if (orderRequest !== undefined && !isObject(orderRequest)) throw new Error("The order request example needs a JSON object.");
      const draft = buildDraft(definition || {}, catalogue, order, orderRequest, isOpenApi ? "" : rawDocs);
      const isSavedCustom = get("api_format") === "custom-json" && Boolean(form.elements.namedItem("supplier_id"));
      input("api_format").value = "custom-json";
      fillIfEmpty("alias", draft.alias);
      fillIfEmpty("base_url", draft.base);
      if (draft.wantsOrder) fillIfEmpty("custom_order_format", "mapped-json");
      // These selects have defaults. Replace them only for a new draft.
      if (!isSavedCustom) {
        for (const key of ["auth_mode", "product_id_type", "reference_location"]) {
          if (draft.fields[key] && !editedFields.has("custom_" + key)) input("custom_" + key).value = draft.fields[key];
        }
      }
      for (const [key, value] of Object.entries(draft.fields)) fillIfEmpty("custom_" + key, value);
      notices = draft.notices;
      review.open = true;
      orderPanel.open = mapped();
      report("Draft ready to review before saving.");
    } catch (error) {
      feedback.textContent = error.message;
    }
  });

  input("api_format").addEventListener("change", () => {
    if (get("api_format") === "custom-json") {
      panel.open = true;
      review.open = true;
    }
  });
  input("custom_order_format").addEventListener("change", () => {
    orderPanel.open = mapped();
    if (get("api_format") === "custom-json") report();
  });
  form.addEventListener("submit", event => {
    if (get("api_format") !== "custom-json" || !report().length) return;
    event.preventDefault();
    panel.open = review.open = true;
    if (mapped()) orderPanel.open = true;
    feedback.scrollIntoView({block: "nearest"});
  });
}

if (typeof document !== "undefined") document.querySelectorAll("[data-vendor-form]").forEach(bindBuilder);
