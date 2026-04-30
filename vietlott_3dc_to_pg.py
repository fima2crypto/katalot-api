"""
Vietlott Max 3D Classic - Scrape & Insert PostgreSQL
Bang: public.kqm3dc

Luu y:
  - Giai Dac biet: chi lay bo so DAU TIEN (ve dau) vd: 671 (khong lay 788)
  - Khong co Giai Phu Dac biet

Cach dung:
  python vietlott_3dc_to_pg.py --ky 00500 --dry-run
  python vietlott_3dc_to_pg.py --ky 00500
  python vietlott_3dc_to_pg.py --from 490 --to 500
  python vietlott_3dc_to_pg.py --latest
  python vietlott_3dc_to_pg.py --sync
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
PAGE_URL = f"{BASE_URL}/vi/trung-thuong/ket-qua-trung-thuong/max-3D"

# Endpoint 3D Classic - thu lan luot
ASHX_CANDIDATES = [
    f"{BASE_URL}/ajaxpro/Vietlott.PlugIn.WebParts.GameMax3DResultDetailWebPart,Vietlott.PlugIn.WebParts.ashx",
    f"{BASE_URL}/ajaxpro/Vietlott.PlugIn.WebParts.Game3DResultDetailWebPart,Vietlott.PlugIn.WebParts.ashx",
    f"{BASE_URL}/ajaxpro/Vietlott.PlugIn.WebParts.GameMax3DClassicResultDetailWebPart,Vietlott.PlugIn.WebParts.ashx",
]
ASHX_3DC = None  # duoc xac dinh tu dong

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


# ── Tu dong tim endpoint hoat dong ───────────────────────────────────────────
def detect_endpoint(render_info: dict) -> str | None:
    global ASHX_3DC
    if ASHX_3DC:
        return ASHX_3DC

    payload = {"ORenderInfo": render_info, "Key": KEY, "DrawId": ""}
    for url in ASHX_CANDIDATES:
        try:
            r = SESSION.post(
                url,
                headers={
                    "X-AjaxPro-Method": "ServerSideDrawResult",
                    "Referer": PAGE_URL,
                },
                data=json.dumps(payload),
                timeout=8,
            )
            body = r.text
            if r.status_code == 200 and '"value"' in body and "not marked" not in body:
                value = r.json().get("value", {})
                if value and not value.get("Error"):
                    short = url.split("/ajaxpro/")[1][:65]
                    print(f"  [ENDPOINT] {short}")
                    ASHX_3DC = url
                    return url
        except Exception:
            pass
    return None


# ── Parse ─────────────────────────────────────────────────────────────────────
def parse_value(value: dict, ky: str) -> dict:
    """Parse API response -> dict khop schema kqm3dc."""

    p1 = value.get("RetExtraParam1", "") or ""
    soup = BeautifulSoup(p1, "html.parser")

    # Ngay + thu
    ngay, thu = None, ""
    for h5 in soup.find_all("h5"):
        m = re.search(r"(\d{2}/\d{2}/\d{4})", h5.get_text())
        if m:
            ngay = datetime.strptime(m.group(1), "%d/%m/%Y").date()
            thu = THU_FROM_WEEKDAY[ngay.weekday()]
            break

    # Bo so theo section
    sections: dict[str, list[str]] = {}
    current = None
    for el in soup.find_all(["h5", "div"]):
        if el.name == "h5":
            txt = el.get_text(strip=True)
            if re.search(r"Đặc biệt", txt) and "phụ" not in txt.lower():
                current = "db"
            elif re.search(r"Nhất", txt):
                current = "g1"
            elif re.search(r"Nhì", txt):
                current = "g2"
            elif re.search(r"Ba", txt) and "bất" not in txt.lower():
                current = "g3"
            else:
                current = None
        elif el.name == "div" and "day_so_ket_qua_v2" in el.get("class", []):
            if current:
                digits = [
                    s.get_text(strip=True)
                    for s in el.find_all("span", class_="bong_tron")
                ]
                num = "".join(digits)
                if len(num) == 3:
                    sections.setdefault(current, []).append(num)

    # Giai DB: lay CA 2 bo so (671 788)
    db_list = sections.get("db", [])
    so_db = " ".join(db_list[:2]) if db_list else None

    so_g1 = " ".join(sections.get("g1", [])) or None
    so_g2 = " ".join(sections.get("g2", [])) or None
    so_g3 = " ".join(sections.get("g3", [])) or None

    # Bang giai thuong tu RetExtraParam2
    p2 = value.get("RetExtraParam2", "") or ""
    soup2 = BeautifulSoup(p2, "html.parser")

    data: dict = {
        "thu": thu,
        "ngay": ngay,
        "ky": ky,
        "db": so_db,
        "g1": so_g1,
        "g2": so_g2,
        "g3": so_g3,
        "db_cnt": 0,
        "db_amt": 1_000_000_000,
        "g1_cnt": 0,
        "g1_amt": 40_000_000,
        "g2_cnt": 0,
        "g2_amt": 10_000_000,
        "g3_cnt": 0,
        "g3_amt": 5_000_000,
        "g4_cnt": 0,
        "g4_amt": 1_000_000,
        "g5_cnt": 0,
        "g5_amt": 150_000,
        "g6_cnt": 0,
        "g6_amt": 40_000,
    }

    for row in soup2.select("table tr"):
        cols = row.find_all(["td", "th"])
        if len(cols) < 3:
            continue
        label = cols[0].get_text(strip=True)
        cnt = parse_cnt(cols[2].get_text(strip=True)) if len(cols) > 2 else 0

        if re.search(r"[Đđ]ặc biệt", label) and "phụ" not in label.lower():
            data["db_cnt"] = cnt
        elif re.search(r"[Nn]hất", label):
            data["g1_cnt"] = cnt
        elif re.search(r"[Nn]h[iì]", label):
            data["g2_cnt"] = cnt
        elif re.search(r"\bBa\b", label):
            data["g3_cnt"] = cnt
        elif re.search(r"t[ưứ]", label, re.I):
            data["g4_cnt"] = cnt
        elif re.search(r"n[aă]m", label, re.I):
            data["g5_cnt"] = cnt
        elif re.search(r"s[áa]u", label, re.I):
            data["g6_cnt"] = cnt

    return data


# ── Fetch 1 ky ───────────────────────────────────────────────────────────────
def fetch_ky(ky: str, render_info: dict) -> dict | None:
    global ASHX_3DC
    ky = ky.zfill(5)
    if not ASHX_3DC:
        ASHX_3DC = detect_endpoint(render_info)
    if not ASHX_3DC:
        print("  [ERROR] Khong xac dinh duoc endpoint 3D Classic.")
        return None
    payload = {"ORenderInfo": render_info, "Key": KEY, "DrawId": ky}
    try:
        r = SESSION.post(
            ASHX_3DC,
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
    global ASHX_3DC
    if not ASHX_3DC:
        ASHX_3DC = detect_endpoint(render_info)
    if not ASHX_3DC:
        return None
    try:
        r = SESSION.post(
            ASHX_3DC,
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
        cur.execute("SELECT COALESCE(MAX(CAST(ky AS INTEGER)), 0) FROM public.kqm3dc;")
        row = cur.fetchone()
    return row[0] if row else 0


# ── Upsert ────────────────────────────────────────────────────────────────────
UPSERT_SQL = """
INSERT INTO public.kqm3dc (
    thu, ngay, ky, db, g1, g2, g3,
    db_cnt, db_amt,
    g1_cnt, g1_amt, g2_cnt, g2_amt,
    g3_cnt, g3_amt, g4_cnt, g4_amt,
    g5_cnt, g5_amt, g6_cnt, g6_amt
) VALUES (
    %(thu)s, %(ngay)s, %(ky)s, %(db)s, %(g1)s, %(g2)s, %(g3)s,
    %(db_cnt)s, %(db_amt)s,
    %(g1_cnt)s, %(g1_amt)s, %(g2_cnt)s, %(g2_amt)s,
    %(g3_cnt)s, %(g3_amt)s, %(g4_cnt)s, %(g4_amt)s,
    %(g5_cnt)s, %(g5_amt)s, %(g6_cnt)s, %(g6_amt)s
)
ON CONFLICT (ky) DO UPDATE SET
    thu=EXCLUDED.thu, ngay=EXCLUDED.ngay,
    db=EXCLUDED.db,
    g1=EXCLUDED.g1, g2=EXCLUDED.g2, g3=EXCLUDED.g3,
    db_cnt=EXCLUDED.db_cnt,
    g1_cnt=EXCLUDED.g1_cnt, g2_cnt=EXCLUDED.g2_cnt,
    g3_cnt=EXCLUDED.g3_cnt, g4_cnt=EXCLUDED.g4_cnt,
    g5_cnt=EXCLUDED.g5_cnt, g6_cnt=EXCLUDED.g6_cnt;
"""


def upsert(conn, data: dict):
    with conn.cursor() as cur:
        cur.execute(UPSERT_SQL, data)
    conn.commit()


def print_data(data: dict):
    print(f"  ngay={data['ngay']}  thu={data['thu']}")
    print(f"  db ={data['db']}")
    print(f"  g1 ={data['g1']}")
    print(f"  g2 ={data['g2']}")
    print(f"  g3 ={data['g3']}")
    print(
        f"  cnt: db={data['db_cnt']} "
        f"g1={data['g1_cnt']} g2={data['g2_cnt']} g3={data['g3_cnt']} "
        f"g4={data['g4_cnt']} g5={data['g5_cnt']} g6={data['g6_cnt']}"
    )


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
        description="Scrape Vietlott Max 3D Classic -> PostgreSQL"
    )
    grp = parser.add_mutually_exclusive_group(required=True)
    grp.add_argument("--ky", type=str, help="1 ky, vi du: 00500")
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
