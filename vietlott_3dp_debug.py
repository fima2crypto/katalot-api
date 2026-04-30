"""
Debug script v2 - Tìm đúng endpoint + method cho Max 3D Pro.

Chạy: python vietlott_3dp_debug.py --ky 00717
"""

import argparse
import json
import re

import requests
from bs4 import BeautifulSoup

BASE_URL = "https://vietlott.vn"
ASHX_ENV = f"{BASE_URL}/ajaxpro/Vietlott.Utility.WebEnvironments,Vietlott.Utility.ashx"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
KEY = "4212bda9"

HEADERS_BASE = {
    "User-Agent": UA,
    "Content-Type": "application/json; charset=utf-8",
    "X-Requested-With": "XMLHttpRequest",
}

THU_FROM_WEEKDAY = {0: "T2", 1: "T3", 2: "T4", 3: "T5", 4: "T6", 5: "T7", 6: "CN"}

# Các endpoint x method cần thử
CANDIDATES = [
    (
        "Vietlott.PlugIn.WebParts.Game3DProResultDetailWebPart,Vietlott.PlugIn.WebParts.ashx",
        "ServerSideDrawResult",
    ),
    (
        "Vietlott.PlugIn.WebParts.Game3DProResultDetailWebPart,Vietlott.PlugIn.WebParts.ashx",
        "GetDrawResult",
    ),
    (
        "Vietlott.PlugIn.WebParts.Game3DProResultDetailWebPart,Vietlott.PlugIn.WebParts.ashx",
        "DrawResult",
    ),
    (
        "Vietlott.PlugIn.WebParts.Game3DProResultDetailWebPart,Vietlott.PlugIn.WebParts.ashx",
        "GetResult",
    ),
    (
        "Vietlott.PlugIn.WebParts.Game3DProResultDetailWebPart,Vietlott.PlugIn.WebParts.ashx",
        "ServerSideGetDrawResult",
    ),
    (
        "Vietlott.PlugIn.WebParts.Game3DProResultDetailWebPart,Vietlott.PlugIn.WebParts.ashx",
        "ServerSideDrawResultNew",
    ),
    (
        "Vietlott.PlugIn.WebParts.Game3DResultDetailWebPart,Vietlott.PlugIn.WebParts.ashx",
        "ServerSideDrawResult",
    ),
    (
        "Vietlott.PlugIn.WebParts.Game3DResultDetailWebPart,Vietlott.PlugIn.WebParts.ashx",
        "GetDrawResult",
    ),
    (
        "Vietlott.PlugIn.WebParts.GameMax3DProResultDetailWebPart,Vietlott.PlugIn.WebParts.ashx",
        "ServerSideDrawResult",
    ),
    (
        "Vietlott.PlugIn.WebParts.GameMax3DProResultDetailWebPart,Vietlott.PlugIn.WebParts.ashx",
        "GetDrawResult",
    ),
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


def debug_ky(ky_quay: str):
    ky_quay = str(ky_quay).zfill(5)
    print(f"\n{'='*60}")
    print(f"  DEBUG Max 3D Pro - Ky {ky_quay}")
    print(f"{'='*60}")

    o_render_info = get_render_info()
    payload = {"ORenderInfo": o_render_info, "Key": KEY, "DrawId": ky_quay}
    referer = f"{BASE_URL}/vi/trung-thuong/ket-qua-trung-thuong/max-3DPro?id={ky_quay}&nocatche=1"

    found_ashx = None
    found_method = None
    found_value = None

    print("\n[STEP] Thu tat ca endpoint x method...\n")
    for ashx_path, method in CANDIDATES:
        url = f"{BASE_URL}/ajaxpro/{ashx_path}"
        headers = {**HEADERS_BASE, "X-AjaxPro-Method": method, "Referer": referer}
        try:
            r = requests.post(
                url, headers=headers, data=json.dumps(payload), timeout=10
            )
            body = r.text[:300]
            is_method_error = "not marked with an AjaxMethod" in body
            has_value = '"value"' in body and not is_method_error

            icon = "OK" if has_value else ("??" if not is_method_error else "XX")
            print(f"  [{icon}] {method}")
            print(f"       {ashx_path[:70]}")
            print(f"       Status={r.status_code} | {body[:120]}")
            print()

            if has_value and found_value is None:
                value = r.json().get("value", {})
                if value and not value.get("Error"):
                    found_ashx = url
                    found_method = method
                    found_value = value

        except Exception as e:
            print(f"  [EX] {method} -> {e}\n")

    # Neu khong tim duoc, thu scrape HTML
    if found_value is None:
        print("\n" + "=" * 60)
        print("  Khong tim duoc AjaxPro. Thu scrape HTML...")
        print("=" * 60)
        try:
            r = requests.get(
                f"{BASE_URL}/vi/trung-thuong/ket-qua-trung-thuong/max-3DPro?id={ky_quay}&nocatche=1",
                headers={"User-Agent": UA, "Referer": BASE_URL},
                timeout=15,
            )
            print(f"  HTML Status: {r.status_code}")
            soup = BeautifulSoup(r.text, "html.parser")

            print("\n  [HTML] Tim class lien quan ket qua:")
            for cls in ["box-result", "result", "prize", "draw", "number", "ketqua"]:
                els = soup.find_all(class_=re.compile(cls, re.I))
                for el in els[:3]:
                    print(f"    .{cls}: {str(el)[:200]}")

            print("\n  [HTML] Tat ca <table>:")
            for i, tbl in enumerate(soup.find_all("table")):
                print(f"\n  table[{i}]:")
                for j, row in enumerate(tbl.find_all("tr")[:5]):
                    cols = [
                        c.get_text(" ", strip=True)[:50]
                        for c in row.find_all(["td", "th"])
                    ]
                    print(f"    row[{j}]: {cols}")

        except Exception as e:
            print(f"  [EX] HTML scrape: {e}")
        return

    # In ket qua
    print(f"\n{'='*60}")
    print("  THANH CONG!")
    print(f"  Endpoint : {found_ashx}")
    print(f"  Method   : {found_method}")
    print(f"  Keys     : {list(found_value.keys())}")
    print(f"{'='*60}")

    p1 = found_value.get("RetExtraParam1", "")
    print(f"\n{'='*60}\n  [RetExtraParam1] Raw HTML:\n{'='*60}")
    print(p1 if p1 else "(trong)")

    soup1 = BeautifulSoup(p1, "html.parser")
    print("\n  Parsed:")
    for tag in ["h5", "h4", "h3", "span", "td", "div"]:
        for el in soup1.find_all(tag)[:8]:
            txt = el.get_text(strip=True)[:100]
            if txt:
                print(f"    <{tag}> class={el.get('class')}  text='{txt}'")

    p2 = found_value.get("RetExtraParam2", "")
    print(f"\n{'='*60}\n  [RetExtraParam2] Raw HTML:\n{'='*60}")
    print(p2 if p2 else "(trong)")

    soup2 = BeautifulSoup(p2, "html.parser")
    print("\n  All <tr>:")
    for i, row in enumerate(soup2.select("table tr")):
        cols = [c.get_text(" ", strip=True) for c in row.select("td, th")]
        print(f"    row[{i}]: {cols}")

    print(f"\n{'='*60}\n  [ALL VALUE FIELDS]\n{'='*60}")
    for k, v in found_value.items():
        print(f"  {k}: {str(v)[:150]}")


if __name__ == "__main__":
    import io
    import sys

    # Fix encoding UTF-8 cho Windows (tránh lỗi cp1252)
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser()
    parser.add_argument("--ky", type=str, required=True)
    args = parser.parse_args()
    debug_ky(args.ky)
    args = parser.parse_args()
    debug_ky(args.ky)
