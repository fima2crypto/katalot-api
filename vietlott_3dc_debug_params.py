"""
Debug - In tat ca RetExtraParam cua Max 3D Classic de tim tab 3D+

Chay: python vietlott_3dc_debug_params.py --ky 01071 > out.txt 2>&1
"""

import argparse
import io
import json
import re
import sys

import requests
from bs4 import BeautifulSoup

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

BASE_URL = "https://vietlott.vn"
ASHX_ENV = f"{BASE_URL}/ajaxpro/Vietlott.Utility.WebEnvironments,Vietlott.Utility.ashx"
KEY = "4212bda9"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"

HEADERS_BASE = {
    "User-Agent": UA,
    "Content-Type": "application/json; charset=utf-8",
    "X-Requested-With": "XMLHttpRequest",
}

ASHX_CANDIDATES = [
    f"{BASE_URL}/ajaxpro/Vietlott.PlugIn.WebParts.GameMax3DResultDetailWebPart,Vietlott.PlugIn.WebParts.ashx",
    f"{BASE_URL}/ajaxpro/Vietlott.PlugIn.WebParts.Game3DResultDetailWebPart,Vietlott.PlugIn.WebParts.ashx",
    f"{BASE_URL}/ajaxpro/Vietlott.PlugIn.WebParts.GameMax3DClassicResultDetailWebPart,Vietlott.PlugIn.WebParts.ashx",
]

SESSION = requests.Session()
SESSION.headers.update(HEADERS_BASE)


def get_render_info():
    r = SESSION.post(
        ASHX_ENV,
        headers={"X-AjaxPro-Method": "ServerSideFrontEndCreateRenderInfo"},
        data=json.dumps({"SiteId": "main.frontend.vi"}),
        timeout=10,
    )
    info = r.json()["value"]
    info["SiteLang"] = "vi"
    return info


def find_endpoint(render_info, ky):
    payload = {"ORenderInfo": render_info, "Key": KEY, "DrawId": ky}
    for url in ASHX_CANDIDATES:
        try:
            r = SESSION.post(
                url,
                headers={
                    "X-AjaxPro-Method": "ServerSideDrawResult",
                    "Referer": f"{BASE_URL}/vi/trung-thuong/ket-qua-trung-thuong/max-3D",
                },
                data=json.dumps(payload),
                timeout=10,
            )
            body = r.text
            if r.status_code == 200 and '"value"' in body and "not marked" not in body:
                value = r.json().get("value", {})
                if value and not value.get("Error"):
                    print(f"[ENDPOINT] {url.split('/ajaxpro/')[1]}")
                    return url, value
        except Exception as e:
            print(f"  [TRY] {url.split('/ajaxpro/')[1][:50]} -> {e}")
    return None, None


def debug_ky(ky):
    ky = ky.zfill(5)
    print(f"\n{'='*60}")
    print(f"  DEBUG Max 3D Classic - Ky {ky}")
    print(f"{'='*60}")

    render_info = get_render_info()
    ashx, value = find_endpoint(render_info, ky)

    if value is None:
        print("[ERROR] Khong tim duoc endpoint.")
        return

    print(f"\n  Value keys: {list(value.keys())}")

    # In tat ca RetExtraParam1..5
    for i in range(1, 6):
        key = f"RetExtraParam{i}"
        p = value.get(key, "") or ""
        print(f"\n{'='*60}")
        print(f"  [{key}] len={len(p)}")
        print(f"{'='*60}")
        if not p:
            print("  (trong)")
            continue

        print(p[:2000])  # in toi da 2000 ky tu

        # Parse bang <table>
        soup = BeautifulSoup(p, "html.parser")
        rows = soup.select("table tr")
        if rows:
            print(f"\n  --> Cac <tr> trong {key}:")
            for j, row in enumerate(rows):
                cols = [
                    c.get_text(" ", strip=True)[:60] for c in row.find_all(["td", "th"])
                ]
                print(f"    row[{j}]: {cols}")

    # In RetNumber, RetDecimal
    print(f"\n{'='*60}")
    print("  [RetNumber / RetDecimal fields]")
    print(f"{'='*60}")
    for k, v in value.items():
        if k.startswith(("RetNumber", "RetDecimal", "JsonData", "RetObject")):
            print(f"  {k}: {str(v)[:200]}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--ky", type=str, required=True, help="Vi du: 01071")
    args = parser.parse_args()
    debug_ky(args.ky)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--ky", type=str, required=True, help="Vi du: 01071")
    args = parser.parse_args()
    debug_ky(args.ky)
