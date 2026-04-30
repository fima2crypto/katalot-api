"""
Vietlott Power 6/55 - Scrape & Insert PostgreSQL
Bang: public.kqp655

Cach dung:
  python vietlott_655_to_pg.py --ky 01317 --dry-run
  python vietlott_655_to_pg.py --ky 01317
  python vietlott_655_to_pg.py --from 1300 --to 1317
  python vietlott_655_to_pg.py --latest
  python vietlott_655_to_pg.py --sync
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
ASHX_655 = f"{BASE_URL}/ajaxpro/Vietlott.PlugIn.WebParts.Game655ResultDetailWebPart,Vietlott.PlugIn.WebParts.ashx"
ASHX_ENV = f"{BASE_URL}/ajaxpro/Vietlott.Utility.WebEnvironments,Vietlott.Utility.ashx"
PAGE_URL = f"{BASE_URL}/vi/trung-thuong/ket-qua-trung-thuong/655"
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
    Parse API response -> dict khop schema kqp655.

    RetExtraParam1:
      - <h5> chua ngay: "Ky quay thuong #01317 ngay 16/04/2026"
      - span.bong_tron.small         -> n1..n6 (so chinh)
      - span.bong_tron.small.active  -> n7 (so power)

    RetExtraParam2: bang giai thuong
      Jackpot 1 | cnt | amt
      Jackpot 2 | cnt | amt
      Giai Nhat | cnt | amt
      Giai Nhi  | cnt | amt
      Giai Ba   | cnt | amt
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

    # So quay
    so_chinh = []
    so_power = None
    for span in soup.select("span.bong_tron.small"):
        txt = span.get_text(strip=True)
        if not txt.isdigit():
            continue
        if "active" in span.get("class", []):
            so_power = txt.zfill(2)
        else:
            so_chinh.append(txt.zfill(2))

    while len(so_chinh) < 6:
        so_chinh.append(None)

    # ── RetExtraParam2: bang giai thuong ────────────────────────────────────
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
        "n7": so_power,
        "jp1_cnt": 0,
        "jp1_amt": 0,
        "jp2_cnt": 0,
        "jp2_amt": 0,
        "g1_cnt": 0,
        "g1_amt": 40_000_000,
        "g2_cnt": 0,
        "g2_amt": 10_000_000,
        "g3_cnt": 0,
        "g3_amt": 300_000,
    }

    for row in soup2.select("table tr"):
        cols = row.find_all(["td", "th"])
        if len(cols) < 4:
            continue
        label = cols[0].get_text(strip=True).lower()
        # Skip header row
        if not re.search(r"\d", cols[2].get_text(strip=True)):
            continue
        cnt = parse_cnt(cols[2].get_text(strip=True))
        amt = parse_amt(cols[3].get_text(strip=True))

        if "jackpot 1" in label or "1" in label and "jack" in label:
            data["jp1_cnt"] = cnt
            data["jp1_amt"] = amt
        elif "jackpot 2" in label or "2" in label and "jack" in label:
            data["jp2_cnt"] = cnt
            data["jp2_amt"] = amt
        elif re.search(r"nh\xe1\xba\xa5t|nhat|nh\u1ea5t|gi\u1ea3i 1|giai 1", label):
            data["g1_cnt"] = cnt
            if amt:
                data["g1_amt"] = amt
        elif re.search(r"nh\xec|nhi|nh\u00ec|gi\u1ea3i 2|giai 2", label):
            data["g2_cnt"] = cnt
            if amt:
                data["g2_amt"] = amt
        elif re.search(r"\bba\b|gi\u1ea3i 3|giai 3", label):
            data["g3_cnt"] = cnt
            if amt:
                data["g3_amt"] = amt

    return data


# ── Fetch 1 ky ───────────────────────────────────────────────────────────────
def fetch_ky(ky: str, render_info: dict) -> dict | None:
    ky = ky.zfill(5)
    payload = {"ORenderInfo": render_info, "Key": KEY, "DrawId": ky}
    try:
        r = SESSION.post(
            ASHX_655,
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
            ASHX_655,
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
        cur.execute("SELECT COALESCE(MAX(CAST(ky AS INTEGER)), 0) FROM public.kqp655;")
        row = cur.fetchone()
    return row[0] if row else 0


# ── Upsert ────────────────────────────────────────────────────────────────────
UPSERT_SQL = """
INSERT INTO public.kqp655 (
    thu, ngay, ky,
    n1, n2, n3, n4, n5, n6, n7,
    jp1_cnt, jp1_amt, jp2_cnt, jp2_amt,
    g1_cnt, g1_amt, g2_cnt, g2_amt,
    g3_cnt, g3_amt
) VALUES (
    %(thu)s, %(ngay)s, %(ky)s,
    %(n1)s, %(n2)s, %(n3)s, %(n4)s, %(n5)s, %(n6)s, %(n7)s,
    %(jp1_cnt)s, %(jp1_amt)s, %(jp2_cnt)s, %(jp2_amt)s,
    %(g1_cnt)s, %(g1_amt)s, %(g2_cnt)s, %(g2_amt)s,
    %(g3_cnt)s, %(g3_amt)s
)
ON CONFLICT (ky) DO UPDATE SET
    thu=EXCLUDED.thu, ngay=EXCLUDED.ngay,
    n1=EXCLUDED.n1, n2=EXCLUDED.n2, n3=EXCLUDED.n3,
    n4=EXCLUDED.n4, n5=EXCLUDED.n5, n6=EXCLUDED.n6, n7=EXCLUDED.n7,
    jp1_cnt=EXCLUDED.jp1_cnt, jp1_amt=EXCLUDED.jp1_amt,
    jp2_cnt=EXCLUDED.jp2_cnt, jp2_amt=EXCLUDED.jp2_amt,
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
    print(f"  so : {nums}  | power={data['n7']}")
    print(
        f"  jp1={data['jp1_cnt']} ({data['jp1_amt']:,})  jp2={data['jp2_cnt']} ({data['jp2_amt']:,})"
    )
    print(f"  cnt: g1={data['g1_cnt']} g2={data['g2_cnt']} g3={data['g3_cnt']}")


# ── Sync ─────────────────────────────────────────────────────────────────────
def sync_missing(dry_run: bool = False, delay: float = 1.2):
    """Sync tu ky moi nhat trong DB+1 den ky moi nhat tren Vietlott."""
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
        description="Scrape Vietlott Power 6/55 -> PostgreSQL"
    )
    grp = parser.add_mutually_exclusive_group(required=True)
    grp.add_argument("--ky", type=str, help="1 ky, vi du: 01317")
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
