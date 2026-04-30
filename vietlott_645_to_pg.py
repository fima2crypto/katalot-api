"""
Vietlott Mega 6/45 - Scrape & Insert PostgreSQL
Bang: public.kqm645

Cach dung:
  python vietlott_645_to_pg.py --ky 01502 --dry-run
  python vietlott_645_to_pg.py --ky 01502
  python vietlott_645_to_pg.py --from 1490 --to 1502
  python vietlott_645_to_pg.py --latest
  python vietlott_645_to_pg.py --sync
"""

import argparse
import io
import json
import os
import re
import sys
import time
from datetime import datetime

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

# ── API ─────────────────────────────────────────────────────────────────────
BASE_URL = "https://vietlott.vn"
ASHX_645 = f"{BASE_URL}/ajaxpro/Vietlott.PlugIn.WebParts.Game645ResultDetailWebPart,Vietlott.PlugIn.WebParts.ashx"
ASHX_ENV = f"{BASE_URL}/ajaxpro/Vietlott.Utility.WebEnvironments,Vietlott.Utility.ashx"
PAGE_URL = f"{BASE_URL}/vi/trung-thuong/ket-qua-trung-thuong/645"
KEY = "4212bda9"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"

HEADERS_BASE = {
    "User-Agent": UA,
    "Content-Type": "application/json; charset=utf-8",
    "X-Requested-With": "XMLHttpRequest",
}

THU_FROM_WEEKDAY = {0: "T2", 1: "T3", 2: "T4", 3: "T5", 4: "T6", 5: "T7", 6: "CN"}

SESSION = requests.Session()
SESSION.headers.update(HEADERS_BASE)


# ── Helpers ───────────────────────────────────────────────────────────────────
def get_render_info() -> dict:
    r = SESSION.post(
        ASHX_ENV,
        headers={"X-AjaxPro-Method": "ServerSideFrontEndCreateRenderInfo"},
        data=json.dumps({"SiteId": "main.frontend.vi"}),
        timeout=10,
    )
    info = r.json()["value"]
    info["SiteLang"] = "vi"
    return info


def parse_cnt(s: str) -> int:
    return int(re.sub(r"\D", "", s) or "0")


def parse_amt(s: str) -> int:
    return int(re.sub(r"\D", "", s) or "0")


# ── Parse ─────────────────────────────────────────────────────────────────────
def parse_value(value: dict, ky: str) -> dict:
    """
    Parse API response -> dict khop schema kqm645.

    RetExtraParam1:
      - <h5> chua ngay: "Ky quay thuong #01502 ngay ..."
      - span.bong_tron.small -> n1..n6 (6 so chinh, khong co so power)

    RetExtraParam2: bang giai thuong
      row[0]: Jackpot | cnt | amt  (hoac thead voi amt)
      row[x]: Giai Nhat | cnt | amt
      row[x]: Giai Nhi  | cnt | amt
      row[x]: Giai Ba   | cnt | amt
    """

    # ── RetExtraParam1: ngay + so quay ──────────────────────────────────────
    p1 = value.get("RetExtraParam1", "") or ""
    soup = BeautifulSoup(p1, "html.parser")

    # Ngay + thu
    ngay, thu = None, ""
    for tag in soup.find_all(["h5", "H5"]):
        m = re.search(r"(\d{2}/\d{2}/\d{4})", tag.get_text())
        if m:
            ngay = datetime.strptime(m.group(1), "%d/%m/%Y").date()
            thu = THU_FROM_WEEKDAY[ngay.weekday()]
            break

    # 6 so chinh - class "bong_tron" (khong co "small")
    so_chinh = []
    for span in soup.find_all("span", class_="bong_tron"):
        txt = span.get_text(strip=True)
        if txt.isdigit():
            so_chinh.append(txt.zfill(2))

    while len(so_chinh) < 6:
        so_chinh.append(None)

    # ── RetExtraParam2: bang giai thuong ────────────────────────────────────
    # Cau truc thuc te:
    # row[0]: header (bo qua)
    # row[1]: Jackpot  | cnt | amt
    # row[2]: Giai Nhat| cnt | amt
    # row[3]: Giai Nhi | cnt | amt
    # row[4]: Giai Ba  | cnt | amt
    p2 = value.get("RetExtraParam2", "") or ""
    soup2 = BeautifulSoup(p2, "html.parser")

    data: dict = {
        "thu": thu,
        "ngay": ngay,
        "ky": ky,
        "n1": so_chinh[0],
        "n2": so_chinh[1],
        "n3": so_chinh[2],
        "n4": so_chinh[3],
        "n5": so_chinh[4],
        "n6": so_chinh[5],
        "jp_cnt": 0,
        "jp_amt": 0,
        "g1_cnt": 0,
        "g1_amt": 10_000_000,
        "g2_cnt": 0,
        "g2_amt": 300_000,
        "g3_cnt": 0,
        "g3_amt": 30_000,
    }

    FIELD_MAP = {
        1: ("jp_cnt", "jp_amt"),
        2: ("g1_cnt", "g1_amt"),
        3: ("g2_cnt", "g2_amt"),
        4: ("g3_cnt", "g3_amt"),
    }

    for i, row in enumerate(soup2.select("table tr")):
        cols = row.find_all(["td", "th"])
        if i in FIELD_MAP and len(cols) >= 4:
            cnt_key, amt_key = FIELD_MAP[i]
            data[cnt_key] = parse_cnt(cols[2].get_text(strip=True))
            amt = parse_amt(cols[3].get_text(strip=True))
            if amt:
                data[amt_key] = amt

    return data


# ── Fetch 1 ky ───────────────────────────────────────────────────────────────
def fetch_ky(ky: str, render_info: dict) -> dict | None:
    ky = ky.zfill(5)
    payload = {"ORenderInfo": render_info, "Key": KEY, "DrawId": ky}
    try:
        r = SESSION.post(
            ASHX_645,
            headers={
                "X-AjaxPro-Method": "ServerSideDrawResult",
                "Referer": f"{PAGE_URL}?id={ky}&nocatche=1",
            },
            data=json.dumps(payload),
            timeout=15,
        )
        r.raise_for_status()
        value = r.json().get("value", {})
        if not value or value.get("Error"):
            print(f"  [SKIP] Ky {ky}: {value.get('InfoMessage', 'no data')}")
            return None
        return parse_value(value, ky)
    except Exception as e:
        print(f"  [ERROR] Ky {ky}: {e}")
        return None


# ── Lay ky moi nhat tren Vietlott ────────────────────────────────────────────
def get_latest_ky_vietlott(render_info: dict) -> str | None:
    try:
        r = SESSION.post(
            ASHX_645,
            headers={"X-AjaxPro-Method": "ServerSideDrawResult", "Referer": PAGE_URL},
            data=json.dumps({"ORenderInfo": render_info, "Key": KEY, "DrawId": ""}),
            timeout=15,
        )
        value = r.json().get("value", {})
        p1 = value.get("RetExtraParam1", "") or ""
        m = re.search(r"#(\d{5})", p1)
        if m:
            return m.group(1)
        ref = str(value.get("RefKeyId") or "")
        m2 = re.search(r"\d{5}", ref)
        if m2:
            return m2.group(0)
    except Exception as e:
        print(f"  [ERROR] get_latest_ky_vietlott: {e}")
    return None


# ── DB helpers ────────────────────────────────────────────────────────────────
def get_latest_ky_in_db(conn) -> int:
    with conn.cursor() as cur:
        cur.execute("SELECT COALESCE(MAX(CAST(ky AS INTEGER)), 0) FROM public.kqm645;")
        row = cur.fetchone()
    return row[0] if row else 0


# ── Upsert ────────────────────────────────────────────────────────────────────
UPSERT_SQL = """
INSERT INTO public.kqm645 (
    thu, ngay, ky,
    n1, n2, n3, n4, n5, n6,
    jp_cnt, jp_amt,
    g1_cnt, g1_amt, g2_cnt, g2_amt,
    g3_cnt, g3_amt
) VALUES (
    %(thu)s, %(ngay)s, %(ky)s,
    %(n1)s, %(n2)s, %(n3)s, %(n4)s, %(n5)s, %(n6)s,
    %(jp_cnt)s, %(jp_amt)s,
    %(g1_cnt)s, %(g1_amt)s, %(g2_cnt)s, %(g2_amt)s,
    %(g3_cnt)s, %(g3_amt)s
)
ON CONFLICT (ky) DO UPDATE SET
    thu=EXCLUDED.thu, ngay=EXCLUDED.ngay,
    n1=EXCLUDED.n1, n2=EXCLUDED.n2, n3=EXCLUDED.n3,
    n4=EXCLUDED.n4, n5=EXCLUDED.n5, n6=EXCLUDED.n6,
    jp_cnt=EXCLUDED.jp_cnt, jp_amt=EXCLUDED.jp_amt,
    g1_cnt=EXCLUDED.g1_cnt, g2_cnt=EXCLUDED.g2_cnt,
    g3_cnt=EXCLUDED.g3_cnt;
"""


def upsert(conn, data: dict):
    with conn.cursor() as cur:
        cur.execute(UPSERT_SQL, data)
    conn.commit()


def print_data(data: dict):
    nums = " ".join(filter(None, [data[f"n{i}"] for i in range(1, 7)]))
    print(f"  ngay={data['ngay']}  thu={data['thu']}")
    print(f"  so : {nums}")
    print(f"  jp={data['jp_cnt']} ({data['jp_amt']:,})")
    print(f"  cnt: g1={data['g1_cnt']} g2={data['g2_cnt']} g3={data['g3_cnt']}")


# ── Sync ─────────────────────────────────────────────────────────────────────
def sync_missing(dry_run: bool = False, delay: float = 1.2):
    print("[INFO] Lay RenderInfo...")
    render_info = get_render_info()

    print("[INFO] Lay ky moi nhat tren Vietlott...")
    latest_vietlott = get_latest_ky_vietlott(render_info)
    if not latest_vietlott:
        print("[ERROR] Khong lay duoc ky moi nhat tu Vietlott.")
        return
    print(f"  -> Vietlott: {latest_vietlott}")

    conn = psycopg2.connect(**DB_CONFIG)
    try:
        latest_db = get_latest_ky_in_db(conn)
        print(f"  -> DB      : {str(latest_db).zfill(5)}")

        ky_from = latest_db + 1
        ky_to = int(latest_vietlott)

        if ky_from > ky_to:
            print("[INFO] DB da cap nhat day du.")
            return

        ky_list = [str(i).zfill(5) for i in range(ky_from, ky_to + 1)]
        print(f"[INFO] Can sync {len(ky_list)} ky: {ky_list[0]} -> {ky_list[-1]}")

        ok = skip = err = 0
        for ky in ky_list:
            print(f"\n[KY {ky}]")
            data = fetch_ky(ky, render_info)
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
            if len(ky_list) > 1:
                time.sleep(delay)

        print(f"\n[DONE] {ok} thanh cong | {skip} bo qua | {err} loi")
    finally:
        conn.close()


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(
        description="Scrape Vietlott Mega 6/45 -> PostgreSQL"
    )
    grp = parser.add_mutually_exclusive_group(required=True)
    grp.add_argument("--ky", type=str, help="1 ky, vi du: 01502")
    grp.add_argument("--from", dest="ky_from", type=int, help="Ky bat dau")
    grp.add_argument("--latest", action="store_true", help="Lay & insert ky moi nhat")
    grp.add_argument(
        "--sync", action="store_true", help="Sync DB+1 -> Vietlott moi nhat"
    )
    parser.add_argument(
        "--to", dest="ky_to", type=int, help="Ky ket thuc (dung voi --from)"
    )
    parser.add_argument(
        "--delay", type=float, default=1.2, help="Delay giua cac ky (giay)"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Chi in, khong insert DB"
    )
    args = parser.parse_args()

    if args.sync:
        sync_missing(dry_run=args.dry_run, delay=args.delay)
        return

    print("[INFO] Lay RenderInfo...")
    render_info = get_render_info()

    if args.latest:
        latest = get_latest_ky_vietlott(render_info)
        if not latest:
            print("[ERROR] Khong lay duoc ky moi nhat.")
            return
        print(f"[INFO] Ky moi nhat: {latest}")
        ky_list = [latest]
    elif args.ky:
        ky_list = [args.ky.zfill(5)]
    else:
        if args.ky_to is None:
            parser.error("--from can dung voi --to")
        ky_list = [str(i).zfill(5) for i in range(args.ky_from, args.ky_to + 1)]

    conn = None if args.dry_run else psycopg2.connect(**DB_CONFIG)
    try:
        for ky in ky_list:
            print(f"\n[KY {ky}]")
            data = fetch_ky(ky, render_info)
            if data is None:
                continue
            print_data(data)
            if not args.dry_run:
                upsert(conn, data)
                print("  [OK] Upsert thanh cong.")
            else:
                print("  [DRY-RUN] Khong insert.")
            if len(ky_list) > 1:
                time.sleep(args.delay)
    finally:
        if conn:
            conn.close()


if __name__ == "__main__":
    main()
