"""
FastAPI - Vietlott Power 655 Analytics API
==========================================
Cài đặt: pip install fastapi uvicorn psycopg2-binary
Chạy   : uvicorn main:app --reload --port 8000
"""

import psycopg2
import psycopg2.extras
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

from lib import calc

# ══════════════════════════════════════════════════════════════
#  CẤU HÌNH DB
# ══════════════════════════════════════════════════════════════
DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "dbname": "katalot",
    "user": "postgres",
    "password": "bin",
}

app = FastAPI(title="Vietlott Power 655 API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Thay bằng domain Next.js khi production
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_db():
    return psycopg2.connect(**DB_CONFIG, cursor_factory=psycopg2.extras.RealDictCursor)


def parse_nums(row: dict) -> list[int]:
    """Lấy 6 số N1-N6 từ row DB."""
    nums = []
    for col in ["n1", "n2", "n3", "n4", "n5", "n6"]:
        v = row.get(col)
        if v is not None:
            try:
                nums.append(int(str(v).strip()))
            except:  # noqa: E722
                pass
    return nums


def format_nums(row: dict) -> str:
    """Hiển thị dãy số dạng '8-16-22-35-39-47-(28)'."""
    nums = []
    for col in ["n1", "n2", "n3", "n4", "n5", "n6"]:
        v = row.get(col)
        if v is not None:
            nums.append(str(int(str(v).strip())))
    n7 = row.get("n7")
    power = f"-({int(str(n7).strip())})" if n7 is not None else ""
    return "-".join(nums) + power


# ══════════════════════════════════════════════════════════════
#  ENDPOINT CHÍNH
# ══════════════════════════════════════════════════════════════


@app.get("/api/power655")
def get_power655(
    so_ky: int = Query(default=20, ge=1, le=500, description="Số kỳ muốn xem"),
    so_ky_tc: int = Query(default=1, ge=1, le=50, description="Số kỳ tham chiếu"),
):

    conn = get_db()
    try:
        cur = conn.cursor()

        # Lấy so_ky + so_ky_tc dòng để có đủ dữ liệu tính toán
        total_fetch = so_ky + so_ky_tc
        cur.execute(
            f"""
            SELECT thu, ngay, ky, n1, n2, n3, n4, n5, n6, n7,
                   jp1_cnt, jp1_amt, jp2_cnt, jp2_amt,
                   g1_cnt,  g1_amt,  g2_cnt,  g2_amt,
                   g3_cnt,  g3_amt
            FROM public.kq655
            WHERE n1 IS NOT NULL
            ORDER BY ky DESC
            LIMIT %s
            """,
            (total_fetch,),
        )
        rows = cur.fetchall()

        if not rows:
            return {"data": []}

        # rows[0] = kỳ mới nhất, rows[-1] = kỳ cũ nhất
        # Chỉ trả về so_ky kỳ đầu tiên, so_ky_tc kỳ còn lại chỉ dùng để tính
        display_rows = list(rows[:so_ky])
        all_rows = list(rows)  # bao gồm cả kỳ tham chiếu

        # Tính MOD: dùng toàn bộ kỳ trong tham chiếu (so_ky_tc kỳ)
        # cho mỗi dòng display, lấy so_ky_tc kỳ ngay trước nó
        result = []
        for i, row in enumerate(display_rows):
            nums = parse_nums(row)
            if not nums:
                continue

            # Lấy kỳ liền trước tuyệt đối trong DB cho T1/G0/P1
            # rows được sort DESC, nên kỳ liền trước = rows[i+1]
            prev_nums = []
            if i + 1 < len(all_rows):
                prev_nums = parse_nums(all_rows[i + 1])

            t1, g0, p1 = calc.calc_t1_g0_p1(nums, prev_nums)

            record = {
                "stt": i + 1,
                "thu": row.get("thu", ""),
                "ngay": str(row.get("ngay", "")),
                "ky": str(row.get("ky", "")).strip(),
                "n1": int(str(row["n1"]).strip()) if row.get("n1") else None,
                "n2": int(str(row["n2"]).strip()) if row.get("n2") else None,
                "n3": int(str(row["n3"]).strip()) if row.get("n3") else None,
                "n4": int(str(row["n4"]).strip()) if row.get("n4") else None,
                "n5": int(str(row["n5"]).strip()) if row.get("n5") else None,
                "n6": int(str(row["n6"]).strip()) if row.get("n6") else None,
                "n7": int(str(row["n7"]).strip()) if row.get("n7") else None,
                # Thống kê
                "decade": calc.calc_decade_counts(nums),  # 0x-1x-2x-3x-4x-5x
                "dd": calc.calc_dd(nums),  # CC/CL/LC/LL
                "sc": calc.calc_sc(nums),  # Số chẵn
                "cam": calc.calc_cam(nums),  # Hàng chục vắng mặt
                "snt": calc.calc_snt(nums),  # Các số nguyên tố
                "snt_cnt": calc.calc_snt_cnt(nums),  # Đếm số nguyên tố
                "xx": calc.calc_xx(nums),  # Số đôi 11,22,33,44,55
                "ke": calc.calc_ke(nums),  # Cặp kề nhau
                # So sánh kỳ trước
                "t1": t1,
                "g0": g0,
                "p1": p1,
                # MOD từ kỳ tham chiếu
                "mod": calc.calc_mod(nums),
                # Tổng
                "sum": calc.calc_sum(nums),
                # Giải thưởng
                "jp1_cnt": row.get("jp1_cnt"),
                "jp1_amt": row.get("jp1_amt"),
                "jp2_cnt": row.get("jp2_cnt"),
                "jp2_amt": row.get("jp2_amt"),
                "g1_cnt": row.get("g1_cnt"),
                "g1_amt": row.get("g1_amt"),
                "g2_cnt": row.get("g2_cnt"),
                "g2_amt": row.get("g2_amt"),
                "g3_cnt": row.get("g3_cnt"),
                "g3_amt": row.get("g3_amt"),
            }
            result.append(record)

        return {"data": result}

    #  return {
    #      "data": result,
    #      "total": len(result),
    #      "so_ky": so_ky,
    #      "so_ky_tc": so_ky_tc,
    #  }

    finally:
        conn.close()


@app.get("/health")
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("maincloud:app", host="127.0.0.1", port=8000, reload=True)
