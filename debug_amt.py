"""
Debug dd_amt parse - chay: python debug_amt.py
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
ASHX_535 = f"{BASE_URL}/ajaxpro/Vietlott.PlugIn.WebParts.Game535ResultDetailWebPart,Vietlott.PlugIn.WebParts.ashx"
KEY = "4212bda9"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
HEADERS = {
    "User-Agent": UA,
    "Content-Type": "application/json; charset=utf-8",
    "X-Requested-With": "XMLHttpRequest",
}

s = requests.Session()
s.headers.update(HEADERS)

r = s.post(
    ASHX_ENV,
    headers={"X-AjaxPro-Method": "ServerSideFrontEndCreateRenderInfo"},
    data=json.dumps({"SiteId": "main.frontend.vi"}),
    timeout=10,
)
info = r.json()["value"]
info["SiteLang"] = "vi"

r2 = s.post(
    ASHX_535,
    headers={
        "X-AjaxPro-Method": "ServerSideDrawResult",
        "Referer": f"{BASE_URL}/vi/trung-thuong/ket-qua-trung-thuong/535?id=00600&nocatche=1",
    },
    data=json.dumps({"ORenderInfo": info, "Key": KEY, "DrawId": "00600"}),
    timeout=15,
)
value = r2.json()["value"]
p2 = value.get("RetExtraParam2", "") or ""
soup = BeautifulSoup(p2, "html.parser")

print("=== TAT CA TR ROWS ===")
for i, row in enumerate(soup.select("table tr")):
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
