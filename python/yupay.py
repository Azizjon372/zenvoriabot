import config
import httpx

BASE = config.YUPAY_BASE_URL
KEY = config.YUPAY_API_KEY


async def _request(path, method="GET", body=None, query=None):
    url = BASE.rstrip("/") + path
    headers = {
        "Authorization": f"Bearer {KEY}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.request(method, url, headers=headers, json=body, params=query)
    try:
        data = r.json()
    except Exception:
        data = r.text
    if r.status_code >= 400:
        msg = (data.get("detail") or data.get("title")) if isinstance(data, dict) else str(data)
        raise Exception(f"{msg or 'YUPAY ' + str(r.status_code)}")
    return data


async def me():
    return await _request("/merchant/v1/me")


async def catalog():
    return await _request("/merchant/v1/catalog")


async def validate_player(body):
    return await _request("/merchant/v1/validate/player", method="POST", body=body)


async def create_order(order):
    return await _request("/merchant/v1/orders", method="POST", body=order)


async def get_order(oid):
    return await _request(f"/merchant/v1/orders/{oid}")
