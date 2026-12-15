"""Run the storefront frontend locally without needing MongoDB Atlas or .env."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB_ADMIN_DIR = ROOT / "WebAdmin" / "sellingbot-main"
if str(WEB_ADMIN_DIR) not in sys.path:
    sys.path.insert(0, str(WEB_ADMIN_DIR))

import mongomock  # noqa: E402
from bson import ObjectId  # noqa: E402

from utils.data_guard import GuardedDatabase  # noqa: E402
from web_admin import app as shop  # noqa: E402
from web_admin.storefront import create_storefront_app  # noqa: E402


SAMPLE_PRODUCTS = [
    {
        "_id": ObjectId(),
        "name": "Spotify ready account",
        "api_product_id": "spotify-1m",
        "api_enabled": True,
        "enabled": True,
        "price_usdt": 1.80,
        "price_inr": 150,
        "shop_order": 1,
        "shop_group": "Streaming",
        "description": "Private Spotify account ready for immediate listening.",
        "min_order_quantity": 1,
        "max_order_quantity": 5,
        "warranty_days": 30,
        "stock": ["acct-1", "acct-2", "acct-3", "acct-4", "acct-5"],
    },
    {
        "_id": ObjectId(),
        "name": "YouTube Premium Lite 3 Months",
        "api_product_id": "youtube-3m",
        "api_enabled": True,
        "enabled": True,
        "price_usdt": 3.00,
        "price_inr": 255,
        "shop_order": 2,
        "shop_group": "Streaming",
        "description": "Ad-free YouTube streaming for 3 months.",
        "min_order_quantity": 1,
        "max_order_quantity": 3,
        "warranty_days": 90,
        "stock": ["acct-1", "acct-2", "acct-3"],
    },
    {
        "_id": ObjectId(),
        "name": "NordVPN Basic 3 Months",
        "api_product_id": "nordvpn-3m",
        "api_enabled": True,
        "enabled": True,
        "price_usdt": 1.80,
        "price_inr": 150,
        "shop_order": 3,
        "shop_group": "VPN & Privacy",
        "description": "High-speed encrypted VPN across 60+ countries.",
        "min_order_quantity": 1,
        "max_order_quantity": 5,
        "warranty_days": 90,
        "stock": ["acct-1", "acct-2", "acct-3", "acct-4"],
    },
    {
        "_id": ObjectId(),
        "name": "CapCut Pro Team · 1,200 credits 1 Month",
        "api_product_id": "capcut-1m",
        "api_enabled": True,
        "enabled": True,
        "price_usdt": 2.50,
        "price_inr": 215,
        "shop_order": 4,
        "shop_group": "Design & Editing",
        "description": "CapCut Pro Team access with 1,200 credits.",
        "min_order_quantity": 1,
        "max_order_quantity": 5,
        "warranty_days": 30,
        "stock": ["acct-1", "acct-2", "acct-3", "acct-4"],
    },
    {
        "_id": ObjectId(),
        "name": "Lovable Lite Links",
        "api_product_id": "lovable-lite",
        "api_enabled": True,
        "enabled": True,
        "price_usdt": 4.00,
        "price_inr": 340,
        "shop_order": 5,
        "shop_group": "AI Tools",
        "description": "Instant Lovable Lite workspace links.",
        "min_order_quantity": 1,
        "max_order_quantity": 5,
        "warranty_days": 30,
        "stock": ["acct-1", "acct-2", "acct-3"],
    },
]


def _seed_preview_db():
    client = mongomock.MongoClient()
    db = client["shopbot_preview"]
    db.products.insert_many(SAMPLE_PRODUCTS)
    return GuardedDatabase(db)


def create_preview_app():
    db = _seed_preview_db()

    # Fallback in case mongomock does not support a MongoDB aggregation expression in _products_with_stock_counts.
    original_get_products = shop.get_products_with_availability

    def safe_get_products(database, include_disabled=False, **kwargs):
        try:
            return original_get_products(database, include_disabled=include_disabled, **kwargs)
        except Exception:
            rows = []
            for p in database.products.find({} if include_disabled else {"enabled": {"$ne": False}}):
                doc = dict(p)
                stock = doc.get("stock") if isinstance(doc.get("stock"), list) else []
                doc["actual_stock"] = len(stock)
                doc["available_stock"] = len(stock)
                doc["pending_stock_quantity"] = 0
                doc["preorder_enabled"] = False
                doc["preorder_max_quantity"] = 0
                doc["preorder_total_limit"] = 0
                doc["active_preorder_quantity"] = 0
                doc["preorder_capacity_remaining"] = None
                doc["external_supplier_available"] = False
                doc["external_supplier_stock"] = 0
                doc["low_stock_threshold"] = int(doc.get("low_stock_threshold") or 5)
                rows.append(doc)
            return sorted(rows, key=lambda r: (r.get("shop_order") or 9999, str(r.get("name") or "")))

    shop.get_products_with_availability = safe_get_products
    app = create_storefront_app(db, shop, mount="")
    # Allow session/CSRF cookies over plain http://127.0.0.1 for local preview.
    app.config["SESSION_COOKIE_SECURE"] = False
    return app


if __name__ == "__main__":
    port = int(os.getenv("PORT") or 8081)
    preview_app = create_preview_app()
    print(f"Storefront preview running at http://127.0.0.1:{port}")
    preview_app.run(host="127.0.0.1", port=port, debug=True, use_reloader=True)
