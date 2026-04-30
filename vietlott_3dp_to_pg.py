"""
Vietlott Max 3D Pro - Scrape & Insert PostgreSQL
Endpoint: GameMax3DProResultDetailWebPart / ServerSideDrawResult
Bang: public.kqm3dp

Cach dung:
  python vietlott_3dp.py --ky 00717
  python vietlott_3dp.py --ky 00717 --dry-run
  python vietlott_3dp.py --from 700 --to 717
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
TABLE_NAME = "public.kqm3dp"
# ── API ─────────────────────────────────────────────────────────────────────
BASE_URL = "https://vietlott.vn"
ASHX_3DP = f"{BASE_URL}/ajaxpro/Vietlott.PlugIn.WebParts.GameMax3DProResultDetailWebPart,Vietlott.PlugIn.WebParts.ashx"
ASHX_ENV = f"{BASE_URL}/ajaxpro/Vietlott.Utility.WebEnvironments,Vietlott.Utility.ashx"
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


def parse_value(value: dict, ky: str) -> dict:
    """Parse API response -> dict khop schema kqm3dp."""

    # ── RetExtraParam1: ngay + bo so chinh (DB, G1, G2, G3) ──────────────
    p1 = value.get("RetExtraParam1", "") or ""
    soup = BeautifulSoup(p1, "html.parser")

    # Ngay
    ngay, thu = None, ""
    for h5 in soup.find_all("h5"):
        m = re.search(r"(\d{2}/\d{2}/\d{4})", h5.get_text())
        if m:
            ngay = datetime.strptime(m.group(1), "%d/%m/%Y").date()
            thu = THU_FROM_WEEKDAY[ngay.weekday()]
            break

    # Bo so: doc theo section header <h5> -> cac div.day_so_ket_qua_v2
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
            elif re.search(r"^Giải Ba$|Ba$", txt):
                current = "g3"
            else:
                current = None
        elif el.name == "div" and "day_so_ket_qua_v2" in el.get("class", []):  # type: ignore
            if current:
                digits = [
                    s.get_text(strip=True)
                    for s in el.find_all("span", class_="bong_tron")
                ]
                num = "".join(digits)
                if len(num) == 3:
                    sections.setdefault(current, []).append(num)

    so_db = " ".join(sections.get("db", []))
    so_g1 = " ".join(sections.get("g1", []))
    so_g2 = " ".join(sections.get("g2", []))
    so_g3 = " ".join(sections.get("g3", []))

    # ── RetExtraParam2: bang giai thuong (SL giai, gia tri, giai phu DB) ──
    p2 = value.get("RetExtraParam2", "") or ""
    soup2 = BeautifulSoup(p2, "html.parser")

    data = {
        "thu": thu,
        "ngay": ngay,
        "ky": ky,
        "db": so_db or None,
        "g1": so_g1 or None,
        "g2": so_g2 or None,
        "g3": so_g3 or None,
        "db_cnt": 0,
        "db_amt": 2_000_000_000,
        "gp_cnt": 0,
        "gp_amt": 400_000_000,
        "g1_cnt": 0,
        "g1_amt": 30_000_000,
        "g2_cnt": 0,
        "g2_amt": 10_000_000,
        "g3_cnt": 0,
        "g3_amt": 4_000_000,
        "g4_cnt": 0,
        "g4_amt": 1_000_000,
        "g5_cnt": 0,
        "g5_amt": 100_000,
        "g6_cnt": 0,
        "g6_amt": 40_000,
    }

    # Cac row trong bang:
    # row[1]: Giai Dac biet    | 237 056        | 0    | 2.000.000.000
    # row[2]: Giai phu Dac biet| 056 237        | 0    | 400.000.000
    # row[3]: Giai Nhat        | ...4 bo so 454 703 844 424 | 3 | 30.000.000
    # row[4]: Giai Nhi         | ...6 bo so ... | 0    | 10.000.000
    # row[5]: Giai Ba          | ...8 bo so ... | 4    | 4.000.000
    # row[6]: Giai tu          | ...20 bo so ...| 59   | 1.000.000
    # row[7]: Giai nam         | ...2 bo so 237 056 | 671 | 100.000
    # row[8]: Giai sau         | ...18 bo so...  | 5325 | 40.000

    for row in soup2.select("table tr"):
        cols = row.find_all(["td", "th"])
        if len(cols) < 3:
            continue
        label = cols[0].get_text(strip=True)
        td1_txt = cols[1].get_text(" ", strip=True)
        cnt = parse_cnt(cols[2].get_text(strip=True)) if len(cols) > 2 else 0
        nums = re.findall(r"\b\d{3}\b", td1_txt)

        if re.search(r"ph[uụ]", label, re.I):  # Giai phu Dac biet
            data["gp_cnt"] = cnt
        elif re.search(r"[Đđ]ặc biệt", label):  # Giai Dac biet
            data["db_cnt"] = cnt
        elif re.search(r"[Nn]hất", label):  # Giai Nhat
            data["g1_cnt"] = cnt
        elif re.search(r"[Nn]h[iì]", label):  # Giai Nhi
            data["g2_cnt"] = cnt
        elif re.search(r"\bBa\b", label):  # Giai Ba
            data["g3_cnt"] = cnt
        elif re.search(r"t[ưứ]", label, re.I):  # Giai tu
            data["g4_cnt"] = cnt
        elif re.search(r"n[aă]m", label, re.I):  # Giai nam
            data["g5_cnt"] = cnt
        elif re.search(r"s[áa]u", label, re.I):  # Giai sau
            data["g6_cnt"] = cnt

    return data


def fetch_ky(ky: str, render_info: dict) -> dict | None:
    ky = ky.zfill(5)
    payload = {"ORenderInfo": render_info, "Key": KEY, "DrawId": ky}
    try:
        r = SESSION.post(
            ASHX_3DP,
            headers={
                "X-AjaxPro-Method": "ServerSideDrawResult",
                "Referer": f"{BASE_URL}/vi/trung-thuong/ket-qua-trung-thuong/max-3DPro?id={ky}&nocatche=1",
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


def get_latest_ky(render_info: dict) -> str | None:
    """Lay ky moi nhat bang cach goi DrawId= -> parse so ky tu RetExtraParam1."""
    try:
        r = SESSION.post(
            ASHX_3DP,
            headers={
                "X-AjaxPro-Method": "ServerSideDrawResult",
                "Referer": f"{BASE_URL}/vi/trung-thuong/ket-qua-trung-thuong/max-3Dpro.html",
            },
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
        print(f"  [ERROR] get_latest_ky: {e}")
    return None


UPSERT_SQL = """
INSERT INTO public.kqm3dp (
    thu, ngay, ky, db,  g1, g2, g3,
    db_cnt, db_amt, gp_cnt, gp_amt,
    g1_cnt, g1_amt, g2_cnt, g2_amt,
    g3_cnt, g3_amt, g4_cnt, g4_amt,
    g5_cnt, g5_amt, g6_cnt, g6_amt
) VALUES (
    %(thu)s, %(ngay)s, %(ky)s, %(db)s, %(g1)s, %(g2)s, %(g3)s,
    %(db_cnt)s, %(db_amt)s, %(gp_cnt)s, %(gp_amt)s,
    %(g1_cnt)s, %(g1_amt)s, %(g2_cnt)s, %(g2_amt)s,
    %(g3_cnt)s, %(g3_amt)s, %(g4_cnt)s, %(g4_amt)s,
    %(g5_cnt)s, %(g5_amt)s, %(g6_cnt)s, %(g6_amt)s
)
ON CONFLICT (ky) DO UPDATE SET
    thu=EXCLUDED.thu, ngay=EXCLUDED.ngay,
    db=EXCLUDED.db, 
    g1=EXCLUDED.g1, g2=EXCLUDED.g2, g3=EXCLUDED.g3,
    db_cnt=EXCLUDED.db_cnt, gp_cnt=EXCLUDED.gp_cnt,
    g1_cnt=EXCLUDED.g1_cnt, g2_cnt=EXCLUDED.g2_cnt,
    g3_cnt=EXCLUDED.g3_cnt, g4_cnt=EXCLUDED.g4_cnt,
    g5_cnt=EXCLUDED.g5_cnt, g6_cnt=EXCLUDED.g6_cnt;
"""


def upsert(conn, data: dict):
    with conn.cursor() as cur:
        cur.execute(UPSERT_SQL, data)
    conn.commit()


def get_latest_ky_in_db(conn) -> int:
    """Lay so ky lon nhat dang co trong DB. Tra ve 0 neu chua co data."""
    with conn.cursor() as cur:
        cur.execute("SELECT COALESCE(MAX(CAST(ky AS INTEGER)), 0) FROM public.kqm3dp;")
        row = cur.fetchone()
    return row[0] if row else 0


def sync_missing(dry_run: bool = False, delay: float = 1.2):
    """
    Tu dong dong bo cac ky con thieu:
      - Lay ky moi nhat trong DB
      - Lay ky moi nhat tren Vietlott
      - Scrape va insert tat ca ky o giua (DB+1 -> Vietlott)
    """
    print("[INFO] Lay RenderInfo...")
    render_info = get_render_info()

    print("[INFO] Lay ky moi nhat tren Vietlott...")
    latest_vietlott = get_latest_ky(render_info)
    if not latest_vietlott:
        print("[ERROR] Khong lay duoc ky moi nhat tu Vietlott.")
        return
    print(f"  -> Vietlott ky moi nhat: {latest_vietlott}")

    conn = psycopg2.connect(**DB_CONFIG)
    try:
        latest_db = get_latest_ky_in_db(conn)
        print(f"  -> DB ky moi nhat    : {str(latest_db).zfill(5)}")

        ky_from = latest_db + 1
        ky_to = int(latest_vietlott)

        if ky_from > ky_to:
            print("[INFO] DB da cap nhat day du, khong co ky nao can them.")
            return

        ky_list = [str(i).zfill(5) for i in range(ky_from, ky_to + 1)]
        print(f"[INFO] Can sync {len(ky_list)} ky: {ky_list[0]} -> {ky_list[-1]}")

        ok, skip, err = 0, 0, 0
        for ky in ky_list:
            print(f"\n[KY {ky}]")
            data = fetch_ky(ky, render_info)
            if data is None:
                skip += 1
                continue

            print("  ngay={data['ngay']}  thu={data['thu']}")
            print("  db={data['db']}  ")
            print(
                f"  cnt: db={data['db_cnt']}  "
                f"g1={data['g1_cnt']} g2={data['g2_cnt']} g3={data['g3_cnt']} "
                f"g4={data['g4_cnt']} g5={data['g5_cnt']} g6={data['g6_cnt']}"
            )

            if not dry_run:
                try:
                    upsert(conn, data)
                    print("  [OK] Upsert thanh cong.")
                    ok += 1
                except Exception as e:
                    print(f"  [ERROR] Upsert that bai: {e}")
                    err += 1
            else:
                print("  [DRY-RUN] Khong insert.")
                ok += 1

            if len(ky_list) > 1:
                time.sleep(delay)

        print(f"\n[DONE] Tong: {ok} thanh cong | {skip} bo qua | {err} loi")

    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description="Scrape Vietlott 3D Pro -> PostgreSQL")
    grp = parser.add_mutually_exclusive_group(required=True)
    grp.add_argument("--ky", type=str, help="1 ky, vi du: 00717")
    grp.add_argument("--from", dest="ky_from", type=int, help="Ky bat dau (so nguyen)")
    grp.add_argument("--latest", action="store_true", help="Tu dong lay ky moi nhat")
    grp.add_argument(
        "--sync",
        action="store_true",
        help="Sync tu ky moi nhat trong DB+1 den ky moi nhat Vietlott",
    )
    parser.add_argument(
        "--to", dest="ky_to", type=int, help="Ky ket thuc (dung voi --from)"
    )
    parser.add_argument(
        "--delay", type=float, default=1.2, help="Delay giua cac ky (giay)"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Chi in data, khong insert DB"
    )
    args = parser.parse_args()

    print("[INFO] Lay RenderInfo...")
    render_info = get_render_info()

    conn = None if args.dry_run else psycopg2.connect(**DB_CONFIG)

    try:
        if args.sync:
            sync_missing(dry_run=args.dry_run, delay=args.delay)
            return

        if args.ky:
            ky_list = [args.ky.zfill(5)]
        elif args.latest:
            latest = get_latest_ky(render_info)
            if not latest:
                print("[ERROR] Khong lay duoc ky moi nhat.")
                return
            print(f"[INFO] Ky moi nhat: {latest}")
            ky_list = [latest]
        else:
            if args.ky_to is None:
                parser.error("--from can dung voi --to")
            ky_list = [str(i).zfill(5) for i in range(args.ky_from, args.ky_to + 1)]

        for ky in ky_list:
            print(f"\n[KY {ky}]")
            data = fetch_ky(ky, render_info)
            if data is None:
                continue

            print(f"  ngay={data['ngay']}  thu={data['thu']}")
            print(f"  db ={data['db']}  ")
            print(f"  g1 ={data['g1']}")
            print(f"  g2 ={data['g2']}")
            print(f"  g3 ={data['g3']}")
            print(
                f"  cnt: db={data['db_cnt']} gp={data['gp_cnt']} "
                f"g1={data['g1_cnt']} g2={data['g2_cnt']} g3={data['g3_cnt']} "
                f"g4={data['g4_cnt']} g5={data['g5_cnt']} g6={data['g6_cnt']}"
            )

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
