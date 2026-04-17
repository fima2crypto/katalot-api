"""
Vietlott Power 6/55 - Lấy dữ liệu & lưu vào PostgreSQL (table: KQ655)
=======================================================================
Cài đặt : pip install requests beautifulsoup4 psycopg2-binary
Chạy 1 kỳ  : python vietlott_655_to_pg.py --ky 01317
Chạy nhiều : python vietlott_655_to_pg.py --ky_tu 01300 --ky_den 01317
Chạy kỳ mới nhất: python vietlott_655_to_pg.py --auto
"""

import argparse
import json
import os
import re
from datetime import date, datetime

import psycopg2
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from psycopg2.extras import execute_values

load_dotenv()

# ═════════════════════════════════════════════════════════════
#  CẤU HÌNH KẾT NỐI POSTGRESQL  ← Chỉnh trong file .env
# ══════════════════════════════════════════════════════════════
DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", 5432)),
    "dbname": os.getenv("DB_NAME", "katalot"),
    "user": os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD", ""),
}
TABLE_NAME = "public.kq655"

# ══════════════════════════════════════════════════════════════
#  CẤU HÌNH API VIETLOTT
# ══════════════════════════════════════════════════════════════
BASE_URL = "https://vietlott.vn"
ASHX_655 = f"{BASE_URL}/ajaxpro/Vietlott.PlugIn.WebParts.Game655ResultDetailWebPart,Vietlott.PlugIn.WebParts.ashx"
ASHX_ENV = f"{BASE_URL}/ajaxpro/Vietlott.Utility.WebEnvironments,Vietlott.Utility.ashx"
KEY = "4212bda9"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/122.0.0.0 Safari/537.36"
)

HEADERS_BASE = {
    "User-Agent": UA,
    "Content-Type": "application/json; charset=utf-8",
    "X-Requested-With": "XMLHttpRequest",
}

# Ánh xạ weekday() → viết tắt lưu DB (0=Thứ Hai … 6=Chủ Nhật)
THU_FROM_WEEKDAY = {0: "T2", 1: "T3", 2: "T4", 3: "T5", 4: "T6", 5: "T7", 6: "CN"}


# ══════════════════════════════════════════════════════════════
#  HÀM GỌI API
# ══════════════════════════════════════════════════════════════
def get_render_info() -> dict:
    r = requests.post(
        ASHX_ENV,
        headers={
            **HEADERS_BASE,
            "X-AjaxPro-Method": "ServerSideFrontEndCreateRenderInfo",
        },
        data=json.dumps({"SiteId": "main.frontend.vi"}),
        timeout=10,
    )
    r.raise_for_status()
    info = r.json()["value"]
    info["SiteLang"] = "vi"
    return info


def _parse_num(text: str) -> int:
    """Chuyển chuỗi số có dấu chấm/phẩy thành int. Ví dụ: '22.169' → 22169."""
    return int(re.sub(r"[.,\s]", "", text.strip())) if text.strip() else 0


def fetch_ky(ky_quay: str) -> dict | None:
    """
    Gọi API Vietlott, parse và trả về dict sẵn sàng INSERT vào KQ655.
    Trả về None nếu kỳ chưa có kết quả.
    """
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
    r.raise_for_status()
    value = r.json().get("value", {})

    if value.get("Error"):
        print(f"  ⚠️  Kỳ {ky_quay}: {value.get('InfoMessage', 'Không có dữ liệu')}")
        return None

    # ── Parse RetExtraParam1: số quay & ngày ──
    soup1 = BeautifulSoup(value.get("RetExtraParam1", ""), "html.parser")

    so_chinh, so_power = [], None
    for span in soup1.select("span.bong_tron.small"):
        so = span.get_text(strip=True)
        if not so.isdigit():
            continue
        if "active" in span.get("class", []):  # type: ignore
            so_power = so.zfill(2)
        else:
            so_chinh.append(so.zfill(2))

    if not so_chinh:
        print(f"  ⚠️  Kỳ {ky_quay}: không parse được số quay.")
        return None

    # Ngày & thứ từ thẻ <h5>: "Kỳ quay thưởng#01333ngày16/04/2026"
    ngay_db: date | None = None
    thu_db: str | None = None
    ky_el = soup1.select_one("h5")
    if ky_el:
        raw = ky_el.get_text(strip=True)
        dm = re.search(r"(\d{2}/\d{2}/\d{4})", raw)
        if dm:
            ngay_db = datetime.strptime(dm.group(1), "%d/%m/%Y").date()
            thu_db = THU_FROM_WEEKDAY[ngay_db.weekday()]

    # ── Parse RetExtraParam2: bảng giải thưởng ──
    soup2 = BeautifulSoup(value.get("RetExtraParam2", ""), "html.parser")
    rows = soup2.select("table tr")

    # Khởi tạo các giá trị giải thưởng
    jp1_cnt = jp1_amt = 0
    jp2_cnt = jp2_amt = 0
    g1_cnt = g1_amt = 0
    g2_cnt = g2_amt = 0
    g3_cnt = g3_amt = 0

    for row in rows:
        cols = [c.get_text(" ", strip=True) for c in row.select("td, th")]
        # Cần ít nhất 4 cột: [tên giải, kết quả, số lượng, giá trị]
        if len(cols) < 4:
            continue
        # Skip header row (cols[2] là chữ, không phải số)
        if not re.search(r"\d", cols[2]):
            continue
        label = cols[0].lower()
        cnt = _parse_num(cols[2])
        amt = _parse_num(cols[3])

        if "jackpot 1" in label or "đặc biệt 1" in label:
            jp1_cnt, jp1_amt = cnt, amt
        elif "jackpot 2" in label or "đặc biệt 2" in label:
            jp2_cnt, jp2_amt = cnt, amt
        elif "giải nhất" in label or "giải 1" in label:
            g1_cnt, g1_amt = cnt, amt
        elif "giải nhì" in label or "giải 2" in label:
            g2_cnt, g2_amt = cnt, amt
        elif "giải ba" in label or "giải 3" in label:
            g3_cnt, g3_amt = cnt, amt

    # Đảm bảo đủ 6 số chính (n1..n6) + 1 số power (n7)
    while len(so_chinh) < 6:
        so_chinh.append(None)

    return {
        "thu": thu_db,
        "ngay": ngay_db,
        "ky": ky_quay,
        "n1": so_chinh[0],
        "n2": so_chinh[1],
        "n3": so_chinh[2],
        "n4": so_chinh[3],
        "n5": so_chinh[4],
        "n6": so_chinh[5],
        "n7": so_power,
        "jp1_cnt": jp1_cnt,
        "jp1_amt": jp1_amt,
        "jp2_cnt": jp2_cnt,
        "jp2_amt": jp2_amt,
        "g1_cnt": g1_cnt,
        "g1_amt": g1_amt,
        "g2_cnt": g2_cnt,
        "g2_amt": g2_amt,
        "g3_cnt": g3_cnt,
        "g3_amt": g3_amt,
    }


# ══════════════════════════════════════════════════════════════
#  HÀM LƯU VÀO POSTGRESQL
# ══════════════════════════════════════════════════════════════
UPSERT_SQL = f"""
INSERT INTO {TABLE_NAME} (
    thu, ngay, ky,
    n1, n2, n3, n4, n5, n6, n7,
    jp1_cnt, jp1_amt,
    jp2_cnt, jp2_amt,
    g1_cnt,  g1_amt,
    g2_cnt,  g2_amt,
    g3_cnt,  g3_amt
) VALUES %s
ON CONFLICT (ky) DO UPDATE SET
    thu     = EXCLUDED.thu,
    ngay    = EXCLUDED.ngay,
    n1      = EXCLUDED.n1,
    n2      = EXCLUDED.n2,
    n3      = EXCLUDED.n3,
    n4      = EXCLUDED.n4,
    n5      = EXCLUDED.n5,
    n6      = EXCLUDED.n6,
    n7      = EXCLUDED.n7,
    jp1_cnt = EXCLUDED.jp1_cnt,
    jp1_amt = EXCLUDED.jp1_amt,
    jp2_cnt = EXCLUDED.jp2_cnt,
    jp2_amt = EXCLUDED.jp2_amt,
    g1_cnt  = EXCLUDED.g1_cnt,
    g1_amt  = EXCLUDED.g1_amt,
    g2_cnt  = EXCLUDED.g2_cnt,
    g2_amt  = EXCLUDED.g2_amt,
    g3_cnt  = EXCLUDED.g3_cnt,
    g3_amt  = EXCLUDED.g3_amt
"""


def row_to_tuple(d: dict) -> tuple:
    return (
        d["thu"],
        d["ngay"],
        d["ky"],
        d["n1"],
        d["n2"],
        d["n3"],
        d["n4"],
        d["n5"],
        d["n6"],
        d["n7"],
        d["jp1_cnt"],
        d["jp1_amt"],
        d["jp2_cnt"],
        d["jp2_amt"],
        d["g1_cnt"],
        d["g1_amt"],
        d["g2_cnt"],
        d["g2_amt"],
        d["g3_cnt"],
        d["g3_amt"],
    )


def save_to_db(records: list[dict]) -> int:
    """Lưu danh sách record vào PostgreSQL. Trả về số dòng đã upsert."""
    if not records:
        return 0
    conn = psycopg2.connect(**DB_CONFIG)
    try:
        with conn:
            with conn.cursor() as cur:
                execute_values(cur, UPSERT_SQL, [row_to_tuple(r) for r in records])
                return cur.rowcount
    finally:
        conn.close()


# ══════════════════════════════════════════════════════════════
#  HÀM AUTO: lấy kỳ mới nhất chưa có trong DB
# ══════════════════════════════════════════════════════════════
def get_max_ky_in_db() -> int:
    conn = psycopg2.connect(**DB_CONFIG)
    try:
        with conn.cursor() as cur:
            cur.execute(f"SELECT MAX(CAST(ky AS INTEGER)) FROM {TABLE_NAME}")
            result = cur.fetchone()[0]
            return result if result else 0
    finally:
        conn.close()


def get_latest_ky_from_api() -> str:
    """Lấy kỳ mới nhất từ trang danh sách kết quả Vietlott."""
    r = requests.get(
        f"{BASE_URL}/vi/trung-thuong/ket-qua-trung-thuong/winning-number-655",
        headers={"User-Agent": UA},
        timeout=10,
    )
    r.raise_for_status()
    # Các kỳ xuất hiện theo thứ tự mới → cũ, lấy match đầu tiên
    m = re.search(r'(?:id|DrawId|drawId)[="\s:]+(\d{5})', r.text)
    if m:
        return m.group(1)
    raise RuntimeError("Không tìm được kỳ mới nhất từ trang Vietlott.")


# ══════════════════════════════════════════════════════════════
#  MAIN
# ══════════════════════════════════════════════════════════════
def main():
    parser = argparse.ArgumentParser(description="Vietlott Power 655 → PostgreSQL")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--ky", type=str, help="Lấy 1 kỳ cụ thể, ví dụ: 01`317`")
    group.add_argument("--ky_tu", type=str, help="Kỳ bắt đầu (dùng kèm --ky_den)")
    group.add_argument(
        "--auto",
        action="store_true",
        help="Tự động lấy các kỳ mới nhất chưa có trong DB",
    )
    parser.add_argument("--ky_den", type=str, help="Kỳ kết thúc (dùng kèm --ky_tu)")
    args = parser.parse_args()

    ky_list: list[str] = []

    if args.ky:
        ky_list = [args.ky.zfill(5)]

    elif args.ky_tu:
        if not args.ky_den:
            parser.error("--ky_tu yêu cầu --ky_den")
        start, end = int(args.ky_tu), int(args.ky_den)
        ky_list = [str(k).zfill(5) for k in range(start, end + 1)]

    elif args.auto:
        max_db = get_max_ky_in_db()
        print(f"  📦 Kỳ lớn nhất trong DB: {max_db}")
        latest = int(get_latest_ky_from_api())
        print(f"  🌐 Kỳ mới nhất trên web : {latest}")
        if latest <= max_db:
            print("  ✅ DB đã cập nhật, không có kỳ mới.")
            return
        ky_list = [str(k).zfill(5) for k in range(max_db + 1, latest + 1)]

    print("=" * 60)
    print(f"  📊 VIETLOTT Power 6/55 → PostgreSQL ({TABLE_NAME})")
    print(f"  🔄 Số kỳ cần lấy: {len(ky_list)}")
    print("=" * 60)

    records = []
    for ky in ky_list:
        print(f"  ⏳ Đang lấy kỳ {ky}...", end=" ")
        try:
            data = fetch_ky(ky)
            if data:
                records.append(data)
                print(
                    f"✅  {data['ngay']}  |  {data['n1']}-{data['n2']}-{data['n3']}-{data['n4']}-{data['n5']}-{data['n6']}  ⚡{data['n7']}"
                )
            else:
                print("(bỏ qua)")
        except Exception as e:
            print(f"❌ Lỗi: {e}")

    if records:
        saved = save_to_db(records)
        print("=" * 60)
        print(f"  💾 Đã upsert {len(records)} kỳ vào {TABLE_NAME}  (rowcount={saved})")
    else:
        print("  ⚠️  Không có dữ liệu nào để lưu.")
    print("=" * 60)


if __name__ == "__main__":
    main()
