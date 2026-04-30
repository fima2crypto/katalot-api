"""
Vietlott Lotto 5/35 - Scrape & Insert PostgreSQL
Bang: public.kql535

Cau truc so:
  RetExtraParam1: 5 so chinh (span.bong_tron) + 1 so bo sung (span.bong_tron.active)
  RetExtraParam2: bang giai thuong
  RetExtraParam3: so ky (plain text)

Cach dung:
  python vietlott_535_to_pg.py --ky 00600 --dry-run
  python vietlott_535_to_pg.py --ky 00600
  python vietlott_535_to_pg.py --from 590 --to 600
  python vietlott_535_to_pg.py --latest
  python vietlott_535_to_pg.py --sync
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
ASHX_ENV = f"{BASE_URL}/ajaxpro/Vietlott.Utility.WebEnvironments,Vietlott.Utility.ashx"
ASHX_535 = f"{BASE_URL}/ajaxpro/Vietlott.PlugIn.WebParts.Game535ResultDetailWebPart,Vietlott.PlugIn.WebParts.ashx"
PAGE_URL = f"{BASE_URL}/vi/trung-thuong/ket-qua-trung-thuong/535"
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


# ── Render info ───────────────────────────────────────────────────────────────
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
    Parse API response -> dict khop schema kql535.

    RetExtraParam1:
      - <H5> chua ngay: "Ky quay thuong #00600 ngay 24/04/2026"
      - <span class="bong_tron small">08</span> x5  -> n1..n5
      - <span class="bong_tron small no-margin-right active">10</span> -> n6 (so bo sung)

    RetExtraParam2: bang giai thuong
      row[0]: header Giai Dac Dac + jackpot amt
      row[1]: header cot
      row[2]: Giai Dac Dac | cnt | amt
      row[3]: Giai Nhat    | cnt | amt
      row[4]: Giai Nhi     | cnt | amt
      row[5]: Giai Ba      | cnt | amt
      row[6]: Giai Tu      | cnt | amt
      row[7]: Giai Nam     | cnt | amt
      row[8]: Giai KK      | cnt | amt

    dot: 5/35 quay 2 lan/ngay
      -> tinh tu ky: le=1, chan=2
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

    # So quay: lay tat ca span.bong_tron
    # So chinh: khong co class "active"
    # So bo sung (n6): co class "active"
    so_chinh = []
    so_bs = None
    for span in soup.find_all("span", class_="bong_tron"):
        txt = span.get_text(strip=True)
        if not txt.isdigit():
            continue
        classes = span.get("class", [])
        if "active" in classes:
            so_bs = txt.zfill(2)
        else:
            so_chinh.append(txt.zfill(2))

    # Pad neu thieu
    while len(so_chinh) < 5:
        so_chinh.append(None)

    n1 = so_chinh[0] if len(so_chinh) > 0 else None
    n2 = so_chinh[1] if len(so_chinh) > 1 else None
    n3 = so_chinh[2] if len(so_chinh) > 2 else None
    n4 = so_chinh[3] if len(so_chinh) > 3 else None
    n5 = so_chinh[4] if len(so_chinh) > 4 else None
    n6 = so_bs

    # dot: le=1, chan=2
    dot = "1" if int(ky) % 2 == 1 else "2"

    # ── RetExtraParam2: bang giai thuong ────────────────────────────────────
    p2 = value.get("RetExtraParam2", "") or ""
    soup2 = BeautifulSoup(p2, "html.parser")

    data: dict = {
        "thu": thu,
        "ngay": ngay,
        "dot": dot,
        "ky": ky,
        "n1": n1,
        "n2": n2,
        "n3": n3,
        "n4": n4,
        "n5": n5,
        "n6": n6,
        "dd_cnt": 0,
        "dd_amt": 0,
        "g1_cnt": 0,
        "g1_amt": 10_000_000,
        "g2_cnt": 0,
        "g2_amt": 5_000_000,
        "g3_cnt": 0,
        "g3_amt": 500_000,
        "g4_cnt": 0,
        "g4_amt": 100_000,
        "g5_cnt": 0,
        "g5_amt": 30_000,
        "kk_cnt": 0,
        "kk_amt": 10_000,
    }

    # Cau truc bang co dinh:
    # row[0]: len=2  -> col[1] = jackpot amt
    # row[1]: header (bo qua)
    # row[2]: Giai DD  -> col[2]=cnt, col[3]=amt
    # row[3]: Giai G1  -> col[2]=cnt, col[3]=amt
    # row[4]: Giai G2
    # row[5]: Giai G3
    # row[6]: Giai G4
    # row[7]: Giai G5
    # row[8]: Giai KK
    FIELD_MAP = {
        2: ("dd_cnt", "dd_amt"),
        3: ("g1_cnt", "g1_amt"),
        4: ("g2_cnt", "g2_amt"),
        5: ("g3_cnt", "g3_amt"),
        6: ("g4_cnt", "g4_amt"),
        7: ("g5_cnt", "g5_amt"),
        8: ("kk_cnt", "kk_amt"),
    }
    for i, row in enumerate(soup2.select("table tr")):
        cols = row.find_all(["td", "th"])
        if i == 0 and len(cols) == 2:
            # Jackpot amt tu row[0]
            data["dd_amt"] = parse_amt(cols[1].get_text(strip=True))
        elif i in FIELD_MAP and len(cols) >= 4:
            cnt_key, amt_key = FIELD_MAP[i]
            data[cnt_key] = parse_cnt(cols[2].get_text(strip=True))
            amt = parse_amt(cols[3].get_text(strip=True))
            if amt:
                data[amt_key] = amt

    # Ky chia: neu g1_amt > 10tr hoac g2_amt > 5tr -> dd_cnt = 88
    if data["g1_amt"] > 10_000_000 or data["g2_amt"] > 5_000_000:
        data["dd_cnt"] = 88

    return data


# ── Fetch 1 ky ───────────────────────────────────────────────────────────────
def fetch_ky(ky: str, render_info: dict) -> dict | None:
    ky = ky.zfill(5)
    payload = {"ORenderInfo": render_info, "Key": KEY, "DrawId": ky}
    try:
        r = SESSION.post(
            ASHX_535,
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
            ASHX_535,
            headers={"X-AjaxPro-Method": "ServerSideDrawResult", "Referer": PAGE_URL},
            data=json.dumps({"ORenderInfo": render_info, "Key": KEY, "DrawId": ""}),
            timeout=15,
        )
        value = r.json().get("value", {})
        # RetExtraParam3 chua so ky plain text: "00600"
        p3 = (value.get("RetExtraParam3", "") or "").strip()
        if re.match(r"^\d{5}$", p3):
            return p3
        # Fallback: lay tu RetExtraParam1
        p1 = value.get("RetExtraParam1", "") or ""
        m = re.search(r"#(\d{5})", p1)
        if m:
            return m.group(1)
    except Exception as e:
        print(f"  [ERROR] get_latest_ky_vietlott: {e}")
    return None


# ── DB helpers ────────────────────────────────────────────────────────────────
def get_latest_ky_in_db(conn) -> int:
    with conn.cursor() as cur:
        cur.execute("SELECT COALESCE(MAX(CAST(ky AS INTEGER)), 0) FROM public.kql535;")
        row = cur.fetchone()
    return row[0] if row else 0


# ── Upsert ────────────────────────────────────────────────────────────────────
UPSERT_SQL = """
INSERT INTO public.kql535 (
    thu, ngay, dot, ky,
    n1, n2, n3, n4, n5, n6,
    dd_cnt, dd_amt,
    g1_cnt, g1_amt, g2_cnt, g2_amt,
    g3_cnt, g3_amt, g4_cnt, g4_amt,
    g5_cnt, g5_amt, kk_cnt, kk_amt
) VALUES (
    %(thu)s, %(ngay)s, %(dot)s, %(ky)s,
    %(n1)s, %(n2)s, %(n3)s, %(n4)s, %(n5)s, %(n6)s,
    %(dd_cnt)s, %(dd_amt)s,
    %(g1_cnt)s, %(g1_amt)s, %(g2_cnt)s, %(g2_amt)s,
    %(g3_cnt)s, %(g3_amt)s, %(g4_cnt)s, %(g4_amt)s,
    %(g5_cnt)s, %(g5_amt)s, %(kk_cnt)s, %(kk_amt)s
)
ON CONFLICT (ky) DO UPDATE SET
    thu=EXCLUDED.thu, ngay=EXCLUDED.ngay, dot=EXCLUDED.dot,
    n1=EXCLUDED.n1, n2=EXCLUDED.n2, n3=EXCLUDED.n3,
    n4=EXCLUDED.n4, n5=EXCLUDED.n5, n6=EXCLUDED.n6,
    dd_cnt=EXCLUDED.dd_cnt, dd_amt=EXCLUDED.dd_amt,
    g1_cnt=EXCLUDED.g1_cnt, g2_cnt=EXCLUDED.g2_cnt,
    g3_cnt=EXCLUDED.g3_cnt, g4_cnt=EXCLUDED.g4_cnt,
    g5_cnt=EXCLUDED.g5_cnt, kk_cnt=EXCLUDED.kk_cnt;
"""


def upsert(conn, data: dict):
    with conn.cursor() as cur:
        cur.execute(UPSERT_SQL, data)
    conn.commit()


def print_data(data: dict):
    print(f"  ngay={data['ngay']}  thu={data['thu']}  dot={data['dot']}")
    print(
        f"  so : {data['n1']} {data['n2']} {data['n3']} {data['n4']} {data['n5']} | {data['n6']}"
    )
    print(
        f"  cnt: dd={data['dd_cnt']} g1={data['g1_cnt']} g2={data['g2_cnt']} "
        f"g3={data['g3_cnt']} g4={data['g4_cnt']} g5={data['g5_cnt']} kk={data['kk_cnt']}"
    )
    print(f"  dd_amt={data['dd_amt']:,}")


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
        description="Scrape Vietlott Lotto 5/35 -> PostgreSQL"
    )
    grp = parser.add_mutually_exclusive_group(required=True)
    grp.add_argument("--ky", type=str, help="1 ky, vi du: 00600")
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
