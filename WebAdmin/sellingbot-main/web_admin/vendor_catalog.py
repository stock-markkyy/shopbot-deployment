"""Owner catalogue previews and explicit imports; never import stock credentials."""
import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_UP

import requests
from bson import ObjectId
from flask import abort, flash, redirect, render_template, request, url_for
from pymongo.errors import DuplicateKeyError
from utils.vendor_custom import MAX_CATALOGUE_BYTES
from utils.vendor_protocol import (
    TELEGRAM_BUYER, catalogue_request, catalogue_rows, vendor_cache_key, vendor_format, vendor_order_format,
)


class CatalogueError(ValueError):
    pass


def fetch_catalogue_payload(supplier, *, timeout=(3, 8)):
    try:
        url, request_options = catalogue_request(supplier)
    except ValueError as exc:
        raise CatalogueError(str(exc)) from exc
    with requests.get(url, timeout=timeout, stream=True, **request_options) as response:
        if response.status_code != 200:
            raise CatalogueError(f'Vendor returned HTTP {response.status_code}. Check its format, base URL and API key.')
        chunks, size = [], 0
        for chunk in response.iter_content(65536):
            size += len(chunk)
            if size > MAX_CATALOGUE_BYTES:
                raise CatalogueError('Vendor catalogue exceeds the 2 MB preview limit.')
            chunks.append(chunk)
    try:
        return json.loads(b''.join(chunks))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CatalogueError('Vendor returned a non-JSON catalogue. Check its base URL and format.') from exc


def fetch_catalogue(supplier):
    payload = fetch_catalogue_payload(supplier)
    try:
        records = catalogue_rows(supplier, payload, limit=1000)
    except ValueError as exc:
        raise CatalogueError(str(exc)) from exc

    legacy = vendor_format(supplier) == TELEGRAM_BUYER
    rows, seen = [], set()
    for record in records:
        product_id = record['product_id']
        if not record['name'] or product_id in seen:
            continue
        seen.add(product_id)
        price, selling_price = None, None
        try:
            wholesale = Decimal(str(record['price']))
            if wholesale.is_finite() and 0 <= wholesale <= 1000000:
                price = str(wholesale)
                if legacy:
                    selling_price = str(max(Decimal('0.01'), wholesale.quantize(Decimal('0.01'), rounding=ROUND_UP)))
        except (ValueError, TypeError, InvalidOperation):
            pass
        if legacy and price is None:
            continue
        rows.append({**record, 'name': record['name'][:180], 'price': price, 'selling_price': selling_price,
                     'description': record['description'][:4000]})
    return rows


def register_vendor_catalog_routes(app, shop):
    app.db.vendor_catalog_snapshots.create_index('expires_at', expireAfterSeconds=0)
    app.db.products.create_index('vendor_import_key', unique=True, sparse=True)

    def vendor(supplier_id):
        if not ObjectId.is_valid(supplier_id):
            abort(404)
        value = app.db.supplier_apis.find_one({'_id': ObjectId(supplier_id), 'enabled': {'$ne': False}})
        if not value:
            abort(404)
        return value

    @app.get('/supplier-apis/<supplier_id>/products')
    @shop.login_required
    @shop.owner_required
    def vendor_products(supplier_id):
        supplier = vendor(supplier_id)
        snapshot = app.db.vendor_catalog_snapshots.find_one({'_id': supplier_id})
        configuration = vendor_cache_key(supplier)[1]
        now = datetime.now(timezone.utc)
        expiry = (snapshot or {}).get('expires_at')
        if expiry and expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        if (not snapshot or snapshot.get('configuration') != configuration or not expiry
                or expiry <= now or request.args.get('refresh') == '1'):
            try:
                rows = fetch_catalogue(supplier)
            except Exception as error:
                message = str(error) if isinstance(error, CatalogueError) else 'Could not load vendor products. Check the connection and try again.'
                flash(message, 'error')
                return redirect(url_for('supplier_apis'))
            snapshot = {'_id': supplier_id, 'revision': uuid.uuid4().hex, 'configuration': configuration, 'rows': rows,
                        'expires_at': now + timedelta(minutes=15)}
            app.db.vendor_catalog_snapshots.replace_one({'_id': supplier_id}, snapshot, upsert=True)
        return render_template('vendor_products.html', supplier=supplier, snapshot=snapshot,
                               catalogue_only=vendor_order_format(supplier) is None)

    @app.post('/supplier-apis/<supplier_id>/products/import')
    @shop.login_required
    @shop.owner_required
    @shop.csrf_required
    def import_vendor_products(supplier_id):
        supplier = vendor(supplier_id)
        if vendor_order_format(supplier) is None:
            flash('Choose a supported order format for this vendor before importing products into your shop.', 'error')
            return redirect(url_for('vendor_products', supplier_id=supplier_id))
        snapshot = app.db.vendor_catalog_snapshots.find_one({'_id': supplier_id, 'revision': request.form.get('revision')})
        expiry = (snapshot or {}).get('expires_at')
        if expiry and expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        if (not expiry or expiry <= datetime.now(timezone.utc)
                or snapshot.get('configuration') != vendor_cache_key(supplier)[1]):
            flash('Preview expired or changed. Load the catalogue again before importing.', 'error')
            return redirect(url_for('vendor_products', supplier_id=supplier_id, refresh=1))
        selected = list(dict.fromkeys(request.form.getlist('selected')))
        if not selected or len(selected) > 100:
            flash('Select between 1 and 100 products.', 'error')
            return redirect(url_for('vendor_products', supplier_id=supplier_id))
        planned = []
        try:
            for index in selected:
                number = int(index)
                if number < 0 or number >= len(snapshot['rows']):
                    raise ValueError()
                row = snapshot['rows'][number]
                price = Decimal(str(request.form.get('price_' + index, '')))
                if not row['supported'] or not price.is_finite() or not Decimal('0.01') <= price <= 1000000 or price != price.quantize(Decimal('0.01')):
                    raise ValueError()
                planned.append((row, float(price)))
        except (ValueError, InvalidOperation):
            flash('Select supported products and enter selling prices of at least 0.01 USDT, with up to two decimal places.', 'error')
            return redirect(url_for('vendor_products', supplier_id=supplier_id))
        added, skipped = 0, 0
        for row, price in planned:
            identity = hashlib.sha256((supplier_id + ':' + row['product_id']).encode()).hexdigest()
            duplicate = app.db.products.find_one({'$or': [
                {'vendor_import_key': identity}, {'name': shop.name_regex(row['name'])},
                {'supplier_fallbacks': {'$elemMatch': {'supplier_id': supplier_id, 'supplier_product_id': row['product_id']}}}]}, {'_id': 1})
            if duplicate:
                skipped += 1
                continue
            document = {'name': row['name'], 'enabled': True, 'price_usdt': price, 'price_inr': 0,
                        'stock': [], 'created_at': datetime.now(timezone.utc), 'warranty_days': 0,
                        'api_enabled': True, 'api_product_id': 'vendor-' + identity[:24],
                        'vendor_import_key': identity, 'description_en': row['description'],
                        'external_supplier_fallback_enabled': True,
                        'supplier_fallbacks': [{'supplier_id': supplier_id, 'supplier_product_id': row['product_id'],
                                                'priority': 1, 'enabled': True}]}
            try:
                result = app.db.products.update_one({'vendor_import_key': identity}, {'$setOnInsert': document}, upsert=True)
                added += int(result.upserted_id is not None)
                skipped += int(result.upserted_id is None)
            except DuplicateKeyError:
                skipped += 1
        shop.log_admin_action(app.db, 'vendor_products_imported', f'vendor={supplier_id} added={added} skipped={skipped}')
        flash(f'Imported {added} product(s); skipped {skipped} existing product(s). Existing prices and stock were kept.', 'success')
        return redirect(url_for('products'))
