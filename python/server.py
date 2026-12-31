import os
import base64
import hashlib
import hmac
import json
import urllib.parse
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
import httpx

import config
import admin
import db
import yupay


def validate_init_data(init_data):
    token = config.TELEGRAM_BOT_TOKEN
    if not init_data:
        return None
    params = dict(urllib.parse.parse_qsl(init_data, keep_blank_values=True))
    # parse_qsl flattens; need original for hash. Re-parse preserving.
    # Use manual parse to keep duplicates? Telegram initData has unique keys mostly.
    hash_val = params.get("hash")
    if not hash_val:
        return None
    params.pop("hash", None)
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    calc = hmac.new(secret, data_check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calc, hash_val):
        return None
    user_str = params.get("user")
    if not user_str:
        return None
    try:
        return json.loads(user_str)
    except Exception:
        return None


def get_user(request: Request):
    init_data = request.headers.get("x-telegram-init-data") or request.query_params.get("initData")
    if not init_data:
        # body
        pass
    u = validate_init_data(init_data) if init_data else None
    if u:
        return u
    if config and os.getenv("NODE_ENV") != "production":
        dev = request.query_params.get("dev_user_id")
        if dev:
            return {"id": int(dev), "first_name": "Dev", "username": "dev"}
    return None


app = FastAPI()


@app.get("/api/health")
async def health():
    return {"ok": True, "time": __import__("datetime").datetime.utcnow().isoformat(), "hasBotToken": bool(config.TELEGRAM_BOT_TOKEN)}


@app.get("/api/me")
async def api_me():
    try:
        return await yupay.me()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/catalog")
async def api_catalog(q: str = None, category: str = None):
    try:
        c = await yupay.catalog()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    brands = c.get("brands", [])
    if category:
        brands = [b for b in brands if b.get("category_slug") == category]
    if q:
        ql = q.lower().strip()
        brands = [b for b in brands if ql in (b.get("name", "") + " " + b.get("slug", "")).lower()]
    out = []
    for b in brands:
        out.append({
            "brand_id": b.get("brand_id"),
            "slug": b.get("slug"),
            "name": b.get("name"),
            "region": b.get("region"),
            "category_slug": b.get("category_slug"),
            "category_name": b.get("category_name"),
            "logo_url": b.get("logo_url"),
            "hero_image_url": b.get("hero_image_url"),
            "product_count": len(b.get("products", [])),
        })
    cats = sorted(set(c.get("brands", []) and [b.get("category_slug") for b in c.get("brands", [])]))
    return {"categories": cats, "brands": out, "total": len(out)}


def apply_override(sku, ov):
    if not ov:
        return dict(sku)
    out = dict(sku)
    if ov.get("price_usd") is not None:
        out["price_usd"] = ov["price_usd"]
    if ov.get("unit_price_usd") is not None:
        out["unit_price_usd"] = ov["unit_price_usd"]
    return out


@app.get("/api/brand/{slug}")
async def api_brand(slug: str):
    try:
        c = await yupay.catalog()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    brand = next((b for b in c.get("brands", []) if b.get("slug") == slug), None)
    if not brand:
        raise HTTPException(status_code=404, detail="Brand not found")
    overrides = db.db.get_price_overrides_map()
    out = dict(brand)
    out["products"] = []
    for p in brand.get("products", []):
        pp = dict(p)
        pp["skus"] = [apply_override(s, overrides.get(s.get("sku_id"))) for s in p.get("skus", [])]
        # mark has_override
        for s in pp["skus"]:
            ov = overrides.get(s.get("sku_id"))
            s["has_override"] = bool(ov)
        out["products"].append(pp)
    return out


@app.post("/api/validate")
async def api_validate(request: Request):
    body = await request.json()
    brand = body.get("brand")
    player_id = body.get("player_id")
    server_id = body.get("server_id")
    payload = {"brand": brand, "player_id": player_id}
    if server_id:
        payload["server_id"] = server_id
    try:
        return await yupay.validate_player(payload)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/order")
async def api_order(request: Request):
    user = get_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Unauthorized: open via Telegram")
    body = await request.json()
    sku_id = body.get("sku_id")
    brand_slug = body.get("brand_slug")
    product_name = body.get("product_name")
    sku_name = body.get("sku_name")
    quantity = body.get("quantity")
    amount_usd = body.get("amount_usd")
    expected_price = body.get("expected_price")
    fulfillment_data = body.get("fulfillment_data") or {}
    import random, time
    merchant_order_id = f"ZV-{user['id']}-{int(time.time()*1000)}-{random.random().__str__()[2:8]}"
    payload = {"merchant_order_id": merchant_order_id, "sku_id": sku_id, "expected_price": expected_price, "fulfillment_data": fulfillment_data}
    if quantity is not None:
        payload["quantity"] = quantity
    if amount_usd is not None:
        payload["amount_usd"] = amount_usd
    try:
        r = await yupay.create_order(payload)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    db.db.upsert_user({"id": user["id"], "username": user.get("username"), "first_name": user.get("first_name"), "last_name": user.get("last_name")})
    db.db.save_order({
        "telegram_user_id": user["id"],
        "merchant_order_id": r.get("merchant_order_id"),
        "order_id": r.get("order_id"),
        "sku_id": r.get("sku_id"),
        "brand_slug": brand_slug,
        "product_name": product_name,
        "sku_name": sku_name,
        "price_usd": r.get("price_usd"),
        "status": r.get("status"),
    })
    return {**r, "merchant_order_id": r.get("merchant_order_id")}


@app.get("/api/order/{oid}")
async def api_get_order(oid: str):
    try:
        r = await yupay.get_order(oid)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    local = db.db.get_order_by_merchant_id(oid)
    if local:
        db.db.update_order(oid, {
            "status": r.get("status"),
            "failure_reason": r.get("failure_reason"),
            "delivery_json": json.dumps(r.get("delivery")) if r.get("delivery") else None,
        })
    return r


@app.get("/api/orders")
async def api_orders(request: Request):
    user = get_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Unauthorized")
    rows = db.db.get_orders_by_user(user["id"], 50)
    out = []
    for r in rows:
        r = dict(r)
        if r.get("delivery_json"):
            try:
                r["delivery"] = json.loads(r["delivery_json"])
            except Exception:
                r["delivery"] = None
        else:
            r["delivery"] = None
        out.append(r)
    return out


@app.post("/api/topup/receipt")
async def api_topup_receipt(request: Request):
    user = get_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Unauthorized")
    body = await request.json()
    amount = body.get("amount")
    image_base64 = body.get("image_base64")
    if not image_base64:
        raise HTTPException(status_code=400, detail="image required")
    base64_str = str(image_base64).split(",", 1)[-1] if "," in str(image_base64) else str(image_base64)
    # strip data url prefix generically
    import re
    base64_str = re.sub(r"^data:image/\w+;base64,", "", str(image_base64))
    try:
        buf = base64.b64decode(base64_str)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid image")
    uploads_dir = os.path.join(os.getcwd(), "uploads")
    os.makedirs(uploads_dir, exist_ok=True)
    filename = f"receipt_{user['id']}_{int(__import__('time').time()*1000)}.jpg"
    file_path = os.path.join(uploads_dir, filename)
    with open(file_path, "wb") as f:
        f.write(buf)
    db.db.save_topup_receipt({"telegram_user_id": user["id"], "amount_usd": float(amount) if amount else 0, "file_path": file_path})
    # notify admins via Telegram HTTP
    admins = [x.strip() for x in os.getenv("ADMIN_TELEGRAM_IDS", "5494002744").split(",") if x.strip()]
    for aid in admins:
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                await client.post(
                    f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/sendPhoto",
                    data={"chat_id": aid, "caption": f"Top-up receipt\nUser: {user['id']}\nAmount: {amount}"},
                    files={"photo": (filename, buf, "image/jpeg")},
                )
        except Exception as e:
            print("notify admin failed", e)
    return {"ok": True, "file": filename}


@app.get("/api/balance")
async def api_balance(request: Request):
    user = get_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Unauthorized")
    return {"balance_usd": db.db.get_user_balance(user["id"])}


# Admin
def require_admin(request: Request):
    user = get_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Unauthorized")
    if not admin.is_admin(user["id"]):
        raise HTTPException(status_code=403, detail="Forbidden: admin only")
    return user


@app.get("/api/admin/check")
async def admin_check(request: Request):
    user = get_user(request)
    return {"is_admin": bool(user and admin.is_admin(user["id"]))}


@app.get("/api/admin/stats")
async def admin_stats(request: Request):
    require_admin(request)
    return {
        "users": db.db.count_users(),
        "orders": db.db.count_orders(),
        "revenue_usd": db.db.revenue_usd(),
        "by_status": db.db.orders_by_status(),
    }


@app.get("/api/admin/users")
async def admin_users(request: Request):
    require_admin(request)
    return db.db.get_all_users(100)


@app.get("/api/admin/orders")
async def admin_orders(request: Request):
    require_admin(request)
    rows = db.db.get_all_orders(100)
    out = []
    for r in rows:
        r = dict(r)
        if r.get("delivery_json"):
            try:
                r["delivery"] = json.loads(r["delivery_json"])
            except Exception:
                r["delivery"] = None
        else:
            r["delivery"] = None
        out.append(r)
    return out


@app.get("/api/admin/products")
async def admin_products(request: Request):
    require_admin(request)
    try:
        c = await yupay.catalog()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    overrides = db.db.get_price_overrides_map()
    out = []
    for b in c.get("brands", []):
        for p in b.get("products", []):
            for s in p.get("skus", []):
                ov = overrides.get(s.get("sku_id"))
                eff = apply_override(s, ov)
                out.append({
                    "brand_slug": b.get("slug"),
                    "brand_name": b.get("name"),
                    "product_name": p.get("name"),
                    "product_kind": p.get("kind"),
                    "sku_id": s.get("sku_id"),
                    "sku_name": s.get("name"),
                    "sku_kind": s.get("kind"),
                    "price_usd": eff.get("price_usd"),
                    "unit_price_usd": eff.get("unit_price_usd"),
                    "retail_price_usd": s.get("retail_price_usd"),
                    "has_override": bool(ov),
                })
    return out


@app.post("/api/admin/product/price")
async def admin_product_price(request: Request):
    require_admin(request)
    body = await request.json()
    sku_id = body.get("sku_id")
    if not sku_id:
        raise HTTPException(status_code=400, detail="sku_id required")
    price_usd = body.get("price_usd")
    unit_price_usd = body.get("unit_price_usd")
    db.db.set_price_override(sku_id, price_usd, unit_price_usd)
    return {"ok": True}


@app.delete("/api/admin/product/price/{sku_id}")
async def admin_delete_price(sku_id: str, request: Request):
    require_admin(request)
    db.db.delete_price_override(sku_id)
    return {"ok": True}


@app.post("/api/admin/balance/add")
async def admin_balance_add(request: Request):
    require_admin(request)
    body = await request.json()
    telegram_id = body.get("telegram_id")
    amount = body.get("amount")
    if telegram_id is None or amount is None:
        raise HTTPException(status_code=400, detail="telegram_id and amount required")
    try:
        amt = float(amount)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid amount")
    new_bal = db.db.add_user_balance(int(telegram_id), amt)
    return {"telegram_id": int(telegram_id), "balance_usd": new_bal}


@app.get("/api/admin/balance/{aid}")
async def admin_balance_get(aid: int, request: Request):
    require_admin(request)
    return {"telegram_id": aid, "balance_usd": db.db.get_user_balance(aid)}


@app.post("/api/admin/order/{oid}/refresh")
async def admin_order_refresh(oid: str, request: Request):
    require_admin(request)
    try:
        r = await yupay.get_order(oid)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    local = db.db.get_order_by_merchant_id(oid)
    if local:
        db.db.update_order(oid, {
            "status": r.get("status"),
            "failure_reason": r.get("failure_reason"),
            "delivery_json": json.dumps(r.get("delivery")) if r.get("delivery") else None,
        })
    return r


# Static
STATIC_DIR = os.path.join(os.path.dirname(__file__), "public")
if not os.path.isdir(STATIC_DIR):
    STATIC_DIR = os.path.join(os.path.dirname(__file__), "..", "public")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
async def root():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


@app.get("/{full_path:path}")
async def spa(full_path: str):
    if full_path.startswith("api"):
        raise HTTPException(status_code=404, detail="Not found")
    file_path = os.path.join(STATIC_DIR, full_path)
    if os.path.isfile(file_path):
        return FileResponse(file_path)
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))
