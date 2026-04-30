"""
Debug 645 - chay: python debug_645.py > out_645.txt 2>&1
"""

import io
import json
import re
import sys

import requests
from bs4 import BeautifulSoup

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

BASE_URL = "https://vietlott.vn"
ASHX_ENV = f"{BASE_URL}/ajaxpro/Vietlott.Utility.WebEnvironments,Vietlott.Utility.ashx"
ASHX_645 = f"{BASE_URL}/ajaxpro/Vietlott.PlugIn.WebParts.Game645ResultDetailWebPart,Vietlott.PlugIn.WebParts.ashx"
KEY = "4212bda9"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
HDR = {
    "User-Agent": UA,
    "Content-Type": "application/json; charset=utf-8",
    "X-Requested-With": "XMLHttpRequest",
}

s = requests.Session()
s.headers.update(HDR)

r = s.post(
    ASHX_ENV,
    headers={"X-AjaxPro-Method": "ServerSideFrontEndCreateRenderInfo"},
    data=json.dumps({"SiteId": "main.frontend.vi"}),
    timeout=10,
)
info = r.json()["value"]
info["SiteLang"] = "vi"

r2 = s.post(
    ASHX_645,
    headers={
        "X-AjaxPro-Method": "ServerSideDrawResult",
        "Referer": f"{BASE_URL}/vi/trung-thuong/ket-qua-trung-thuong/645?id=01502&nocatche=1",
    },
    data=json.dumps({"ORenderInfo": info, "Key": KEY, "DrawId": "01502"}),
    timeout=15,
)
value = r2.json()["value"]

# ── RetExtraParam1 ──
p1 = value.get("RetExtraParam1", "") or ""
print("=== RetExtraParam1 RAW (500 chars) ===")
print(p1[:500])
soup1 = BeautifulSoup(p1, "html.parser")
print("\n=== TAT CA SPAN ===")
for sp in soup1.find_all("span"):
    print(f"  class={sp.get('class',[])}  text='{sp.get_text(strip=True)}'")

# ── RetExtraParam2 ──
p2 = value.get("RetExtraParam2", "") or ""
print("\n=== RetExtraParam2 TR ROWS ===")
soup2 = BeautifulSoup(p2, "html.parser")
for i, row in enumerate(soup2.select("table tr")):
    cols = row.find_all(["td", "th"])
    print(f"row[{i}] len={len(cols)}:")
    for j, col in enumerate(cols):
        print(
            f"  col[{j}]: tag={col.name} attrs={col.attrs} text='{col.get_text(strip=True)[:80]}'"
        )
    print(f"row[{i}] len={len(cols)}:")
    for j, col in enumerate(cols):
        print(
            f"  col[{j}]: tag={col.name} attrs={col.attrs} text='{col.get_text(strip=True)[:80]}'"
        )
    print(f"row[{i}] len={len(cols)}:")
    for j, col in enumerate(cols):
        print(
            f"  col[{j}]: tag={col.name} attrs={col.attrs} text='{col.get_text(strip=True)[:80]}'"
        )
