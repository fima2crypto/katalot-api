"""
Debug script - Tim endpoint lay danh sach ky / ky moi nhat cua Max 3D Pro.

Chay: python vietlott_3dp_debug_list.py > output_list.txt 2>&1
"""

import io
import json
import sys

import requests

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

BASE_URL = "https://vietlott.vn"
ASHX_ENV = f"{BASE_URL}/ajaxpro/Vietlott.Utility.WebEnvironments,Vietlott.Utility.ashx"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
KEY = "4212bda9"

HEADERS_BASE = {
    "User-Agent": UA,
    "Content-Type": "application/json; charset=utf-8",
    "X-Requested-With": "XMLHttpRequest",
}

# Endpoint chinh cua 3D Pro (da xac dinh)
ASHX_3DP = f"{BASE_URL}/ajaxpro/Vietlott.PlugIn.WebParts.GameMax3DProResultDetailWebPart,Vietlott.PlugIn.WebParts.ashx"

# Cac method co the tra ve danh sach ky
LIST_METHODS = [
    "ServerSideGetDrawList",
    "GetDrawList",
    "ServerSideDrawList",
    "GetListDraw",
    "ServerSideGetLatestDraw",
    "GetLatestDraw",
    "ServerSideGetCurrentDraw",
    "GetCurrentDraw",
    "ServerSideGetNewestDraw",
    "ServerSideGetDrawHistory",
    "GetDrawHistory",
    "ServerSideGetDrawByDate",
    "ServerSideInit",
    "Init",
    "ServerSideLoadData",
    "LoadData",
]

# Cac WebPart khac co the chua danh sach
LIST_WEBPARTS = [
    "Vietlott.PlugIn.WebParts.GameMax3DProResultListWebPart,Vietlott.PlugIn.WebParts.ashx",
    "Vietlott.PlugIn.WebParts.Game3DProResultListWebPart,Vietlott.PlugIn.WebParts.ashx",
    "Vietlott.PlugIn.WebParts.GameMax3DProWebPart,Vietlott.PlugIn.WebParts.ashx",
    "Vietlott.PlugIn.WebParts.Game3DProListWebPart,Vietlott.PlugIn.WebParts.ashx",
]


def get_render_info():
    r = requests.post(
        ASHX_ENV,
        headers={
            **HEADERS_BASE,
            "X-AjaxPro-Method": "ServerSideFrontEndCreateRenderInfo",
        },
        data=json.dumps({"SiteId": "main.frontend.vi"}),
        timeout=10,
    )
    info = r.json()["value"]
    info["SiteLang"] = "vi"
    return info


def try_method(url, method, payload, referer):
    try:
        r = requests.post(
            url,
            headers={**HEADERS_BASE, "X-AjaxPro-Method": method, "Referer": referer},
            data=json.dumps(payload),
            timeout=10,
        )
        body = r.text
        is_err = "not marked with an AjaxMethod" in body
        has_val = '"value"' in body and not is_err

        if is_err:
            return "XX", body[:80]
        elif r.status_code == 500:
            return "500", body[:80]
        elif has_val:
            return "OK", body[:300]
        else:
            return "??", body[:80]
    except Exception as e:
        return "EX", str(e)


def main():
    referer = f"{BASE_URL}/vi/trung-thuong/ket-qua-trung-thuong/max-3Dpro.html"

    print("[INFO] Lay RenderInfo...")
    o_render = get_render_info()

    # Payload khong co DrawId - de lay ky moi nhat / danh sach
    payloads = [
        {"ORenderInfo": o_render, "Key": KEY},
        {"ORenderInfo": o_render, "Key": KEY, "DrawId": ""},
        {"ORenderInfo": o_render, "Key": KEY, "PageIndex": 0, "PageSize": 10},
        {"ORenderInfo": o_render, "Key": KEY, "DrawId": "", "PageIndex": 0},
    ]

    print("\n" + "=" * 60)
    print("  PHAN 1: Thu method tren endpoint chinh (GameMax3DPro...)")
    print("=" * 60)
    for method in LIST_METHODS:
        for i, payload in enumerate(payloads[:2]):  # chi thu 2 payload dau
            icon, body = try_method(ASHX_3DP, method, payload, referer)
            if icon != "XX":  # chi in neu khong phai method error
                print(f"  [{icon}] {method} (payload#{i})")
                print(f"       {body[:150]}")
                print()

    print("\n" + "=" * 60)
    print("  PHAN 2: Thu WebPart khac (List/History...)")
    print("=" * 60)
    for wp in LIST_WEBPARTS:
        url = f"{BASE_URL}/ajaxpro/{wp}"
        for method in [
            "ServerSideDrawResult",
            "ServerSideGetDrawList",
            "GetDrawList",
            "ServerSideInit",
            "Init",
        ]:
            icon, body = try_method(url, method, payloads[0], referer)
            if icon != "XX":
                print(f"  [{icon}] {wp[:60]}")
                print(f"         method={method}")
                print(f"         {body[:150]}")
                print()

    print("\n" + "=" * 60)
    print("  PHAN 3: Ky moi nhat - thu DrawId='' tren endpoint chinh")
    print("=" * 60)
    icon, body = try_method(
        ASHX_3DP,
        "ServerSideDrawResult",
        {"ORenderInfo": o_render, "Key": KEY, "DrawId": ""},
        referer,
    )
    print(f"  [{icon}] DrawId='' -> {body[:300]}")

    # Neu co OK thi in day du
    if icon == "OK":
        try:
            val = (
                json.loads(body.split('"value":')[1].rsplit("}", 1)[0] + "}")
                if '"value"' in body
                else {}
            )
            print("\n  Value keys:", list(val.keys()) if val else "?")
            for k in ["RetNumber", "RetExtraParam1", "JsonData"]:
                print(f"  {k}: {str(val.get(k,''))[:200]}")
        except Exception:
            pass


if __name__ == "__main__":
    main()


if __name__ == "__main__":
    main()
