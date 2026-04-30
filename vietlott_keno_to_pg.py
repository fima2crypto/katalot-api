"""
Vietlott Keno - Scrape & Insert PostgreSQL
Bang: public.kqkeno

- Ky dau tien: 0279077 = 28/04/2026 06:08
- Gio: tinh tu context (cung ngay +8p, sang ngay moi reset 06:08)
- Scrape HTML tu Vietlott

Cach dung:
  python vietlott_keno_to_pg.py --ky 279077 --dry-run
  python vietlott_keno_to_pg.py --ky 279077
  python vietlott_keno_to_pg.py --from 279077 --to 279200
  python vietlott_keno_to_pg.py --latest
  python vietlott_keno_to_pg.py --sync
"""

import argparse
import io
import os
import re
import sys
import time
from datetime import date, datetime, timedelta

import psycopg2
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
load_dotenv()

# ── Cau hinh DB ─────────────────────────────────────────────────────────────
DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", 5432)),
    "dbname": os.getenv("DB_NAME", "katalot"),
    "user": os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD", ""),
}

# ── URL ──────────────────────────────────────────────────────────────────────
BASE_URL = "https://vietlott.vn"
DETAIL_URL = f"{BASE_URL}/vi/trung-thuong/ket-qua-trung-thuong/view-detail-keno-result?id={{:07d}}"
LATEST_URL = "https://ketquaday.vn/ket-qua-keno"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
HEADERS = {
    "User-Agent": UA,
    "Referer": f"{BASE_URL}/vi/trung-thuong/ket-qua-trung-thuong/winning-number-keno",
}

THU_FROM_WEEKDAY = {0: "T2", 1: "T3", 2: "T4", 3: "T5", 4: "T6", 5: "T7", 6: "CN"}

SESSION = requests.Session()
SESSION.headers.update(HEADERS)

# ── Hang so ──────────────────────────────────────────────────────────────────
KY_DAU_TIEN = 279077  # 28/04/2026 06:08
PHUT_CACH = 8
GIO_DAU = "06:08"

BAC_TRUNG = {
    10: [10, 9, 8, 7, 6, 5, 0],
    9: [9, 8, 7, 6, 5, 4, 0],
    8: [8, 7, 6, 5, 4, 0],
    7: [7, 6, 5, 4, 3],
    6: [6, 5, 4, 3],
    5: [5, 4, 3],
    4: [4, 3, 2],
    3: [3, 2],
    2: [2],
    1: [1],
}
TAB_KEYS = [
    "chon_10",
    "chon_9",
    "chon_8",
    "chon_7",
    "chon_6",
    "chon_5",
    "chon_4",
    "chon_3",
    "chon_2",
    "chon_1",
]


# ── Tinh gio tu context ───────────────────────────────────────────────────────
def calc_gio(ngay: date, ngay_truoc: date | None, gio_truoc: str | None) -> str:
    """Cung ngay: +8p. Sang ngay moi hoac chua co context: reset 06:08."""
    if ngay_truoc is None or gio_truoc is None or ngay != ngay_truoc:
        return GIO_DAU
    h, m = map(int, gio_truoc.split(":"))
    tong = h * 60 + m + PHUT_CACH
    return f"{tong // 60:02d}:{tong % 60:02d}"


# ── Parse tab giai thuong ─────────────────────────────────────────────────────
def parse_tab(pane) -> dict:
    result = {}
    table = pane.select_one("table.tabSelNumberInfo") or pane.select_one("table")
    if not table:
        return result
    for row in table.select("tr"):
        cols = row.select("td")
        if len(cols) < 2:
            continue
        m = re.search(r"Tr[uùú]ng\s+(\d+)", cols[0].get_text(strip=True))
        if not m:
            continue
        so_trung = int(m.group(1))
        val = cols[1].get_text(strip=True)
        sl = re.search(r"S[oố]\s+l[uư][oợ]ng[:\s]*(\d+)", val)
        result[so_trung] = int(sl.group(1)) if sl else 0
    return result


def to_bac_string(bac: int, trung_dict: dict) -> str:
    return ",".join(f"{muc:02d}-{trung_dict.get(muc, 0):02d}" for muc in BAC_TRUNG[bac])


# ── Fetch & parse 1 ky ────────────────────────────────────────────────────────
def fetch_ky(
    ky_so: int, ngay_truoc: date | None = None, gio_truoc: str | None = None
) -> dict | None:
    url = DETAIL_URL.format(ky_so)
    try:
        res = SESSION.get(url, timeout=15)
        if res.status_code != 200:
            print(f"  [SKIP] Ky {ky_so}: HTTP {res.status_code}")
            return None

        if f"#{ky_so:07d}" not in res.text and str(ky_so) not in res.text:
            print(f"  [SKIP] Ky {ky_so}: Khong tim thay du lieu")
            return None

        soup = BeautifulSoup(res.text, "html.parser")

        # 20 so ket qua
        so_list = [
            int(span.get_text(strip=True))
            for span in soup.select("span.bong_tron.small")
            if span.get_text(strip=True).isdigit()
        ]
        if len(so_list) != 20:
            print(f"  [SKIP] Ky {ky_so}: parse duoc {len(so_list)} so (can 20)")
            return None

        n20 = " ".join(f"{n:02d}" for n in sorted(so_list))

        # Ngay: lay tu div.chitietketqua hoac table[0]
        ngay = None
        div_kq = soup.find("div", class_="chitietketqua")
        if div_kq:
            m = re.search(r"(\d{2}/\d{2}/\d{4})", div_kq.get_text())
            if m:
                ngay = datetime.strptime(m.group(1), "%d/%m/%Y").date()
        if not ngay:
            tables = soup.find_all("table")
            if tables:
                rows = tables[0].find_all("tr")
                if len(rows) > 2:
                    cols = rows[2].find_all("td")
                    if cols:
                        m = re.search(r"(\d{2}/\d{2}/\d{4})", cols[0].get_text())
                        if m:
                            ngay = datetime.strptime(m.group(1), "%d/%m/%Y").date()
        if not ngay:
            for tag in soup.find_all("div", style=re.compile(r"display.*none", re.I)):
                tag.decompose()
            m = re.search(r"(\d{2}/\d{2}/\d{4})", soup.get_text())
            if m:
                ngay = datetime.strptime(m.group(1), "%d/%m/%Y").date()

        thu = THU_FROM_WEEKDAY[ngay.weekday()] if ngay else ""
        gio = calc_gio(ngay, ngay_truoc, gio_truoc)

        # Tab giai thuong
        tab_panes = soup.select("div.tab-content div.tab-pane")
        if not tab_panes:
            tab_panes = [soup.find("div", id=f"tab-{i}") for i in range(1, 11)]
            tab_panes = [p for p in tab_panes if p]

        parsed_tabs = {
            TAB_KEYS[i]: parse_tab(pane) for i, pane in enumerate(tab_panes[:10])
        }
        b = {
            bac: to_bac_string(bac, parsed_tabs.get(f"chon_{bac}", {}))
            for bac in range(10, 0, -1)
        }

        ky_str = str(ky_so).zfill(7)

        return {
            "thu": thu,
            "ngay": ngay,
            "gio": gio,
            "ky": ky_str,
            "n20": n20,
            "b10": b[10],
            "b09": b[9],
            "b08": b[8],
            "b07": b[7],
            "b06": b[6],
            "b05": b[5],
            "b04": b[4],
            "b03": b[3],
            "b02": b[2],
            "b01": b[1],
        }

    except Exception as e:
        print(f"  [ERROR] Ky {ky_so}: {e}")
        return None


# ── Lay ky moi nhat tu ketquaday.vn ──────────────────────────────────────────
def get_latest_ky_site() -> int | None:
    try:
        res = SESSION.get(LATEST_URL, timeout=10)
        matches = re.findall(r"ket-qua-keno-ky-(\d+)", res.text)
        if matches:
            return max(int(k) for k in matches)
    except Exception as e:
        print(f"  [ERROR] get_latest_ky_site: {e}")
    return None


# ── DB helpers ────────────────────────────────────────────────────────────────
def get_latest_in_db(conn) -> tuple[int | None, date | None, str | None]:
    """Tra ve (ky_so, ngay, gio) cua ky moi nhat trong DB."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT CAST(ky AS INTEGER), ngay, gio
            FROM public.kqkeno
            ORDER BY CAST(ky AS INTEGER) DESC
            LIMIT 1;
        """
        )
        row = cur.fetchone()
    if row and row[0]:
        return row[0], row[1], row[2]
    return None, None, None


# ── Upsert ────────────────────────────────────────────────────────────────────
UPSERT_SQL = """
INSERT INTO public.kqkeno (
    thu, ngay, gio, ky, n20,
    b10, b09, b08, b07, b06,
    b05, b04, b03, b02, b01
) VALUES (
    %(thu)s, %(ngay)s, %(gio)s, %(ky)s, %(n20)s,
    %(b10)s, %(b09)s, %(b08)s, %(b07)s, %(b06)s,
    %(b05)s, %(b04)s, %(b03)s, %(b02)s, %(b01)s
)
ON CONFLICT (ky) DO UPDATE SET
    thu=EXCLUDED.thu, ngay=EXCLUDED.ngay, gio=EXCLUDED.gio,
    n20=EXCLUDED.n20,
    b10=EXCLUDED.b10, b09=EXCLUDED.b09, b08=EXCLUDED.b08,
    b07=EXCLUDED.b07, b06=EXCLUDED.b06, b05=EXCLUDED.b05,
    b04=EXCLUDED.b04, b03=EXCLUDED.b03, b02=EXCLUDED.b02,
    b01=EXCLUDED.b01;
"""


def upsert(conn, data: dict):
    with conn.cursor() as cur:
        cur.execute(UPSERT_SQL, data)
    conn.commit()


def print_data(data: dict):
    print(
        f"  ngay={data['ngay']}  thu={data['thu']}  gio={data['gio']}  ky={data['ky']}"
    )
    print(f"  n20={data['n20']}")


# ── Sync ─────────────────────────────────────────────────────────────────────
def sync_missing(
    dry_run: bool = False, delay: float = 1.0, start_ky: int | None = None
):
    """Sync tu ky moi nhat trong DB+1 den ky moi nhat tren site."""
    print("[INFO] Lay ky moi nhat tren ketquaday.vn...")
    latest_site = get_latest_ky_site()
    if not latest_site:
        print("[ERROR] Khong lay duoc ky moi nhat.")
        return
    print(f"  -> Site: {latest_site}")

    conn = psycopg2.connect(**DB_CONFIG)
    try:
        latest_db_ky, latest_db_ngay, latest_db_gio = get_latest_in_db(conn)

        if latest_db_ky:
            print(
                f"  -> DB  : ky={latest_db_ky}  ngay={latest_db_ngay}  gio={latest_db_gio}"
            )
            ky_from = latest_db_ky + 1
            ngay_truoc = latest_db_ngay
            gio_truoc = latest_db_gio
        else:
            default_start = start_ky if start_ky else KY_DAU_TIEN
            print(f"  -> DB  : trong, bat dau tu ky {default_start}")
            ky_from = default_start
            ngay_truoc = None
            gio_truoc = None

        ky_to = latest_site
        if ky_from > ky_to:
            print("[INFO] DB da cap nhat day du.")
            return

        ky_list = list(range(ky_from, ky_to + 1))
        print(f"[INFO] Can sync {len(ky_list)} ky: {ky_list[0]} -> {ky_list[-1]}")

        ok = skip = err = 0
        for ky_so in ky_list:
            print(f"\n[KY {ky_so}]")
            data = fetch_ky(ky_so, ngay_truoc, gio_truoc)
            if data is None:
                skip += 1
                continue
            print_data(data)
            if not dry_run:
                try:
                    upsert(conn, data)
                    print("  [OK] Upsert thanh cong.")
                    ok += 1
                except Exception as e:
                    print(f"  [ERROR] {e}")
                    err += 1
            else:
                print("  [DRY-RUN] Khong insert.")
                ok += 1
            ngay_truoc = data["ngay"]
            gio_truoc = data["gio"]
            time.sleep(delay)

        print(f"\n[DONE] {ok} thanh cong | {skip} bo qua | {err} loi")
    finally:
        conn.close()


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="Scrape Vietlott Keno -> PostgreSQL")
    grp = parser.add_mutually_exclusive_group(required=True)
    grp.add_argument("--ky", type=int, help="1 ky, vi du: 279077")
    grp.add_argument("--from", dest="ky_from", type=int, help="Ky bat dau")
    grp.add_argument("--latest", action="store_true", help="Lay & insert ky moi nhat")
    grp.add_argument("--sync", action="store_true", help="Sync DB+1 -> site moi nhat")
    parser.add_argument(
        "--to", dest="ky_to", type=int, help="Ky ket thuc (dung voi --from)"
    )
    parser.add_argument(
        "--delay", type=float, default=1.0, help="Delay giua cac ky (giay)"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Chi in, khong insert DB"
    )
    parser.add_argument(
        "--start-ky",
        dest="start_ky",
        type=int,
        default=None,
        help="Ky bat dau khi DB trong (dung voi --sync)",
    )
    args = parser.parse_args()

    if args.sync:
        sync_missing(dry_run=args.dry_run, delay=args.delay, start_ky=args.start_ky)
        return

    if args.latest:
        print("[INFO] Lay ky moi nhat tu site...")
        latest = get_latest_ky_site()
        if not latest:
            print("[ERROR] Khong lay duoc ky moi nhat.")
            return
        print(f"[INFO] Ky moi nhat: {latest}")
        ky_list = [latest]
    elif args.ky:
        ky_list = [args.ky]
    else:
        if args.ky_to is None:
            parser.error("--from can dung voi --to")
        ky_list = list(range(args.ky_from, args.ky_to + 1))

    conn = None if args.dry_run else psycopg2.connect(**DB_CONFIG)
    try:
        ngay_truoc: date | None = None
        gio_truoc: str | None = None
        for ky_so in ky_list:
            print(f"\n[KY {ky_so}]")
            data = fetch_ky(ky_so, ngay_truoc, gio_truoc)
            if data is None:
                continue
            print_data(data)
            if not args.dry_run:
                upsert(conn, data)
                print("  [OK] Upsert thanh cong.")
            else:
                print("  [DRY-RUN] Khong insert.")
            ngay_truoc = data["ngay"]
            gio_truoc = data["gio"]
            if len(ky_list) > 1:
                time.sleep(args.delay)
    finally:
        if conn:
            conn.close()


if __name__ == "__main__":
    main()
