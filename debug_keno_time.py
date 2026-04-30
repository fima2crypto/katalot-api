"""
Debug - Xem gio quay co trong HTML Keno khong
Chay: python debug_keno_time.py > out_keno_time.txt 2>&1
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

url = "https://vietlott.vn/vi/trung-thuong/ket-qua-trung-thuong/view-detail-keno-result?id=0279076"
res = requests.get(url, headers=HDR, timeout=15)
soup = BeautifulSoup(res.text, "html.parser")

# Tim tat ca chuoi co dang gio phut
print("=== Tim gio (HH:MM hoac HH:MM:SS) trong HTML ===")
times = re.findall(r"\d{1,2}:\d{2}(?::\d{2})?", res.text)
print("Tat ca match:", list(set(times)))

# Tim trong the h4, h5, h3, span, div co class lien quan
print("\n=== Tim trong cac the header/title ===")
for tag in soup.find_all(["h3", "h4", "h5", "p", "span", "div"]):
    txt = tag.get_text(strip=True)
    if re.search(r"\d{1,2}:\d{2}", txt) and len(txt) < 200:
        print(f"  <{tag.name}> class={tag.get('class',[])}  text='{txt[:150]}'")

# Tim raw trong text
print("\n=== Tim dong chua gio trong raw HTML ===")
for line in res.text.splitlines():
    if re.search(r"\d{1,2}:\d{2}", line) and len(line.strip()) < 300 and line.strip():
        print(f"  {line.strip()[:200]}")
print("\n=== Tim dong chua gio trong raw HTML ===")
for line in res.text.splitlines():
    if re.search(r"\d{1,2}:\d{2}", line) and len(line.strip()) < 300 and line.strip():
        print(f"  {line.strip()[:200]}")
print("\n=== Tim dong chua gio trong raw HTML ===")
for line in res.text.splitlines():
    if re.search(r"\d{1,2}:\d{2}", line) and len(line.strip()) < 300 and line.strip():
        print(f"  {line.strip()[:200]}")
