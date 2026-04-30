"""
Debug HTML ky 275867
Chay: python debug_keno_275867.py > out_275867.txt 2>&1
"""

import io
import re
import sys

import requests
from bs4 import BeautifulSoup

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
HDR = {
    "User-Agent": UA,
    "Referer": "https://vietlott.vn/vi/trung-thuong/ket-qua-trung-thuong/winning-number-keno",
}

url = "https://vietlott.vn/vi/trung-thuong/ket-qua-trung-thuong/view-detail-keno-result?id=0275867"
res = requests.get(url, headers=HDR, timeout=15)
soup = BeautifulSoup(res.text, "html.parser")

print(f"Status: {res.status_code}")
print(f"'#0275867' in text: {'#0275867' in res.text}")
print(f"'275867' in text: {'275867' in res.text}")

# Tim cac span chua so
print("\n=== TAT CA SPAN CO SO ===")
for sp in soup.find_all("span"):
    txt = sp.get_text(strip=True)
    if txt.isdigit() and 1 <= int(txt) <= 80:
        print(f"  class={sp.get('class',[])} text='{txt}'")

# Tim div chua so ket qua
print("\n=== DIV CO THE CHUA SO KET QUA ===")
for div in soup.find_all("div"):
    cls = div.get("class", [])
    txt = div.get_text(strip=True)[:100]
    if any(
        k in str(cls)
        for k in ["ket_qua", "result", "ketqua", "so_", "ball", "number", "bong"]
    ):
        print(f"  class={cls} text='{txt}'")

# Tim tab-pane va cau truc giai thuong
print("\n=== TAB PANE ===")
panes = soup.select("div.tab-pane")
print(f"So tab-pane: {len(panes)}")
for i, p in enumerate(panes[:3]):
    print(
        f"  pane[{i}] id={p.get('id','')} class={p.get('class',[])} len={len(p.get_text())}"
    )

# Tim table
print("\n=== TABLES ===")
for i, tbl in enumerate(soup.find_all("table")):
    rows = tbl.find_all("tr")
    print(f"  table[{i}] rows={len(rows)}")
    for j, row in enumerate(rows[:3]):
        cols = [c.get_text(strip=True)[:40] for c in row.find_all(["td", "th"])]
        print(f"    row[{j}]: {cols}")

# Raw HTML 2000 chars dau
print("\n=== RAW HTML (2000 chars) ===")
print(res.text[:2000])

# Raw HTML 2000 chars dau
print("\n=== RAW HTML (2000 chars) ===")
print(res.text[:2000])

# Raw HTML 2000 chars dau
print("\n=== RAW HTML (2000 chars) ===")
print(res.text[:2000])
