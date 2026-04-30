from typing import Optional

import psycopg2.extras
from fastapi import APIRouter, HTTPException, Query

from core.database import get_db

router = APIRouter(prefix="/keno", tags=["KENO"])

PRIMES = {
    2,
    3,
    5,
    7,
    11,
    13,
    17,
    19,
    23,
    29,
    31,
    37,
    41,
    43,
    47,
    53,
    59,
    61,
    67,
    71,
    73,
    79,
}
DOUBLES = {11, 22, 33, 44, 55, 66, 77, 88}
BACS = [f"b{str(i).zfill(2)}" for i in range(1, 11)]  # b01..b10
TRUNGS = [f"T{str(i).zfill(2)}" for i in range(11)]  # T00..T10


def parse_numbers(s: str) -> list:
    if not s:
        return []
    return [int(x) for x in s.strip().split() if x.strip().isdigit()]


def parse_bac_string(s: str) -> dict:
    """
    Parse chuỗi bXX -> dict {TYY: ZZ}
    Ví dụ: "06-06,05-19,00-42" -> {"T06": 6, "T05": 19, "T00": 42}
    """
    result = {}
    if not s:
        return result
    for part in s.strip().split(","):
        part = part.strip()
        if "-" in part:
            yy, zz = part.split("-", 1)
            try:
                result[f"T{yy.zfill(2)}"] = int(zz)
            except ValueError:
                pass
    return result


def compute_btt(bac_data: dict, gtkeno: dict, bac_num: int) -> int:
    """Tính tổng tiền thưởng cho 1 bậc."""
    col = f"b{str(bac_num).zfill(2)}"
    total = 0
    for trung_key, sl in bac_data.items():
        don_vi = (gtkeno.get(trung_key) or {}).get(col)
        if don_vi and sl:
            total += don_vi * sl
    return total


def compute_stats(nums: list, prev_nums: list = None) -> dict:
    if prev_nums:
        prev_set = set(prev_nums)
        g0 = sorted([n for n in nums if n in prev_set])
    else:
        g0 = []
    xx = [n for n in nums if n in DOUBLES]
    snt = [n for n in nums if n in PRIMES]
    ht = {f"ht{i}": len([n for n in snt if n // 10 == i]) for i in range(8)}
    vt = {f"vt{i}": len([n for n in snt if n % 10 == i]) for i in [1, 2, 3, 5, 7, 9]}
    h = {f"h{i}": len([n for n in nums if n // 10 == i]) for i in range(9)}
    v = {f"v{i}": len([n for n in nums if n % 10 == i]) for i in range(10)}
    return {
        "g0": sorted(g0),
        "g0_count": len(g0),
        "xx": sorted(xx),
        "xx_count": len(xx),
        "snt": sorted(snt),
        "snt_count": len(snt),
        **ht,
        **vt,
        **h,
        **v,
    }


def check_jackpot(row: dict) -> dict:
    """Kiem tra ky co trung full so theo nhom bac."""
    green = False  # B05, B06, B07
    red = False  # B08, B09, B10
    bac_trung = []
    for i in range(5, 11):
        col = f"b{str(i).zfill(2)}"
        raw = (row.get(col) or "").strip()
        bac_data = parse_bac_string(raw)
        key = f"T{str(i).zfill(2)}"
        if bac_data.get(key, 0) > 0:
            bac_trung.append(i)
            if i <= 7:
                green = True
            else:
                red = True
    return {
        "jackpot_green": green,
        "jackpot_red": red,
        "bac_trung": bac_trung,
    }


def row_to_dict(row: dict, prev_nums: list = None) -> dict:
    nums = parse_numbers(row.get("n20", "") or "")
    stats = compute_stats(nums, prev_nums)
    return {
        "thu": (row.get("thu") or "").strip(),
        "ngay": str(row.get("ngay", "")),
        "gio": (row.get("gio") or "").strip(),
        "ky": (row.get("ky") or "").strip(),
        "nums": nums,
        **check_jackpot(row),
        **stats,
    }


def load_gtkeno(conn) -> dict:
    """Load bảng gtkeno -> {TYY: {b01: int, ...}}"""
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("SELECT * FROM public.gtkeno")
    rows = cur.fetchall()
    result = {}
    for row in rows:
        trung = (row["trung"] or "").strip()
        result[trung] = {col: row[col] for col in BACS}
    return result


def row_to_giai(row: dict, gtkeno: dict) -> dict:
    """
    Parse 1 row kqkeno -> dữ liệu giải thưởng.
    {
        ngay, gio, ky,
        btt_tong: int,
        bacs: {
            b01: { btt: int, trungs: {T00: ZZ, ...} },
            ...
            b10: { btt: int, trungs: {T00: ZZ, ...} },
        }
    }
    """
    bacs_result = {}
    btt_tong = 0

    for i in range(1, 11):
        col = f"b{str(i).zfill(2)}"
        raw = (row.get(col) or "").strip()
        bac_data = parse_bac_string(raw)
        btt = compute_btt(bac_data, gtkeno, i)
        btt_tong += btt
        bacs_result[col] = {
            "btt": btt,
            "trungs": bac_data,
        }

    return {
        "ngay": str(row.get("ngay", "")),
        "gio": (row.get("gio") or "").strip(),
        "ky": (row.get("ky") or "").strip(),
        "btt_tong": btt_tong,
        "bacs": bacs_result,
    }


# ==================== ENDPOINTS ====================


@router.get("/last")
def get_keno(
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ngay: Optional[str] = Query(default=None, description="Lọc theo ngày YYYY-MM-DD"),
):
    conn = get_db()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        if ngay:
            cur.execute(
                "SELECT * FROM public.kqkeno WHERE ngay = %s ORDER BY ky DESC LIMIT %s OFFSET %s",
                (ngay, limit + 1, offset),
            )
        else:
            cur.execute(
                "SELECT * FROM public.kqkeno ORDER BY ky DESC LIMIT %s OFFSET %s",
                (limit + 1, offset),
            )
        rows = cur.fetchall()

        count_cur = conn.cursor()
        if ngay:
            count_cur.execute(
                "SELECT COUNT(*) FROM public.kqkeno WHERE ngay = %s", (ngay,)
            )
        else:
            count_cur.execute("SELECT COUNT(*) FROM public.kqkeno")
        total = count_cur.fetchone()[0]

        result = []
        for i, row in enumerate(rows[:limit]):
            prev_nums = None
            if i + 1 < len(rows):
                prev_nums = parse_numbers(rows[i + 1].get("n20", "") or "")
            result.append(row_to_dict(dict(row), prev_nums))

        return {"total": total, "limit": limit, "offset": offset, "data": result}
    finally:
        conn.close()


@router.get("/giai")
def get_keno_giai(
    limit: int = Query(default=20, ge=1, le=200),
    ngay: Optional[str] = Query(default=None, description="Lọc theo ngày YYYY-MM-DD"),
):
    """
    Trả về dữ liệu giải thưởng nhiều kỳ liên tiếp.
    Mỗi kỳ gồm: ngay, gio, ky, btt_tong, btt từng bậc, và chi tiết T00-T10 theo từng bậc.
    """
    conn = get_db()
    try:
        gtkeno = load_gtkeno(conn)

        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        if ngay:
            cur.execute(
                "SELECT * FROM public.kqkeno WHERE ngay = %s ORDER BY ky DESC LIMIT %s",
                (ngay, limit),
            )
        else:
            cur.execute(
                "SELECT * FROM public.kqkeno ORDER BY ky DESC LIMIT %s",
                (limit,),
            )
        rows = cur.fetchall()

        result = [row_to_giai(dict(row), gtkeno) for row in rows]

        return {"limit": limit, "data": result}
    finally:
        conn.close()


@router.get("/giai/{ky}")
def get_keno_giai_by_ky(ky: str):
    conn = get_db()
    try:
        gtkeno = load_gtkeno(conn)
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute(
            "SELECT * FROM public.kqkeno WHERE ky = %s",
            (ky,),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy kỳ này")
        return row_to_giai(dict(row), gtkeno)
    finally:
        conn.close()


@router.get("/jackpot")
def get_keno_jackpot(
    tu_ngay: Optional[str] = Query(default=None, description="Tu ngay YYYY-MM-DD"),
    den_ngay: Optional[str] = Query(default=None, description="Den ngay YYYY-MM-DD"),
    limit: int = Query(default=200, ge=1, le=2000),
):
    """Tra ve danh sach cac ky trung full so tu bac 5 tro len."""
    conn = get_db()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        if tu_ngay and den_ngay:
            cur.execute(
                "SELECT * FROM public.kqkeno WHERE ngay BETWEEN %s AND %s ORDER BY ky DESC",
                (tu_ngay, den_ngay),
            )
        elif tu_ngay:
            cur.execute(
                "SELECT * FROM public.kqkeno WHERE ngay >= %s ORDER BY ky DESC",
                (tu_ngay,),
            )
        elif den_ngay:
            cur.execute(
                "SELECT * FROM public.kqkeno WHERE ngay <= %s ORDER BY ky DESC",
                (den_ngay,),
            )
        else:
            cur.execute(
                "SELECT * FROM public.kqkeno ORDER BY ky DESC LIMIT %s",
                (limit,),
            )
        rows = cur.fetchall()

        result = []
        for row in rows:
            row = dict(row)
            jp = check_jackpot(row)
            if jp["bac_trung"]:
                result.append(
                    {
                        "ngay": str(row.get("ngay", "")),
                        "gio": (row.get("gio") or "").strip(),
                        "ky": (row.get("ky") or "").strip(),
                        "bac_trung": jp["bac_trung"],
                        "jackpot_green": jp["jackpot_green"],
                        "jackpot_red": jp["jackpot_red"],
                    }
                )

        return {"total": len(result), "data": result}
    finally:
        conn.close()


@router.get("/{ky}")
def get_keno_by_ky(ky: str):
    conn = get_db()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute(
            "SELECT * FROM public.kqkeno WHERE ky <= %s ORDER BY ky DESC LIMIT 2",
            (ky,),
        )
        rows = cur.fetchall()
        if not rows or rows[0]["ky"].strip() != ky.strip():
            raise HTTPException(status_code=404, detail="Không tìm thấy kỳ này")
        prev_nums = None
        if len(rows) > 1:
            prev_nums = parse_numbers(rows[1].get("n20", "") or "")
        return row_to_dict(dict(rows[0]), prev_nums)
    finally:
        conn.close()
