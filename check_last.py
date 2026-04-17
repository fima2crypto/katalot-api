import re

import requests
from bs4 import BeautifulSoup

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
r = requests.get(
    "https://vietlott.vn/vi/trung-thuong/ket-qua-trung-thuong/winning-number-655",
    headers={"User-Agent": UA},
    timeout=10,
)
soup = BeautifulSoup(r.text, "html.parser")

# Tìm tất cả link hoặc element chứa số kỳ 5 chữ số
for m in re.findall(r'(?:id|DrawId|drawId|ky)[="\s:]+(\d{5})', r.text)[:10]:
    print(m)

# Hoặc in 3000 ký tự đầu để xem cấu trúc
print(r.text[:3000])
