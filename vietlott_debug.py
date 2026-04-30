"""
Debug script - In ra raw HTML của RetExtraParam1 & RetExtraParam2
để kiểm tra cấu trúc thực tế từ API Vietlott.

Chạy: python vietlott_debug.py --ky 01317
"""

import re
import json
import argparse
import requests
from bs4 import BeautifulSoup

BASE_URL = "https://vietlott.vn"
ASHX_655 = f"{BASE_URL}/ajaxpro/Vietlott.PlugIn.WebParts.Game655ResultDetailWebPart,Vietlott.PlugIn.WebParts.ashx"
ASHX_ENV = f"{BASE_URL}/ajaxpro/Vietlott.Utility.WebEnvironments,Vietlott.Utility.ashx"
KEY = "4212bda9"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"

HEADERS_BASE = {
    "User-Agent": UA,
    "Content-Type": "application/json; charset=utf-8",
    "X-Requested-With": "XMLHttpRequest",
}

THU_FROM_WEEKDAY = {0: "T2", 1: "T3", 2: "T4", 3: "T5", 4: "T6", 5: "T7", 6: "CN"}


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
    headers = {
        **HEADERS_BASE,
        "Referer": f"{BASE_URL}/vi/trung-thuong/ket-qua-trung-thuong/655?id={ky_quay}&nocatche=1",
    }

    o_render_info = get_render_info()
    payload = {"ORenderInfo": o_render_info, "Key": KEY, "DrawId": ky_quay}

    r = requests.post(
        ASHX_655,
        headers={**headers, "X-AjaxPro-Method": "ServerSideDrawResult"},
        data=json.dumps(payload),
        timeout=10,
    )
    value = r.json().get("value", {})

    if value.get("Error"):
        print(f"❌ Lỗi API: {value.get('InfoMessage')}")
        return

    # ── DEBUG RetExtraParam1 ──────────────────────────────────────
    p1 = value.get("RetExtraParam1", "")
    soup1 = BeautifulSoup(p1, "html.parser")

    print("\n" + "=" * 60)
    print("  [RetExtraParam1] Raw HTML:")
    print("=" * 60)
    print(p1)

    print("\n" + "=" * 60)
    print("  [RetExtraParam1] Parsed:")
    print("=" * 60)
    ky_el = soup1.select_one("h5")
    if ky_el:
        raw = ky_el.get_text(strip=True)
        print(f"  h5 text: '{raw}'")
        dm = re.search(r"(\d{2}/\d{2}/\d{4})", raw)
        if dm:
            from datetime import datetime

            ngay = datetime.strptime(dm.group(1), "%d/%m/%Y").date()
            thu = THU_FROM_WEEKDAY[ngay.weekday()]
            print(f"  → ngay={ngay}  thu={thu}")
    else:
        print("  ⚠️  Không tìm thấy thẻ <h5>")

    so_chinh, so_power = [], None
    for span in soup1.select("span.bong_tron.small"):
        so = span.get_text(strip=True)
        cls = span.get("class", [])
        print(f"  span class={cls}  text='{so}'")
        if so.isdigit():
            if "active" in cls:  # type: ignore
                so_power = so.zfill(2)
            else:
                so_chinh.append(so.zfill(2))

    print(f"  → so_chinh={so_chinh}  so_power={so_power}")

    # ── DEBUG RetExtraParam2 ──────────────────────────────────────
    p2 = value.get("RetExtraParam2", "")
    soup2 = BeautifulSoup(p2, "html.parser")

    print("\n" + "=" * 60)
    print("  [RetExtraParam2] Raw HTML:")
    print("=" * 60)
    print(p2)

    print("\n" + "=" * 60)
    print("  [RetExtraParam2] All <tr> rows:")
    print("=" * 60)
    for i, row in enumerate(soup2.select("table tr")):
        cols = [c.get_text(" ", strip=True) for c in row.select("td, th")]
        print(f"  row[{i}]: {cols}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--ky", type=str, required=True, help="Kỳ quay, ví dụ: 01317")
    args = parser.parse_args()
    debug_ky(args.ky)
