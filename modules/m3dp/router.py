import psycopg2.extras
from fastapi import APIRouter, Query

from core.database import get_db

router = APIRouter(prefix="/m3dp", tags=["Max DP3"])


def split_to_dict(prefix, value, count):
    parts = str(value).split()
    parts += [""] * (count - len(parts))
    return {f"{prefix}_{i+1}": parts[i] for i in range(count)}


@router.get("/last")
def get_m3dp(so_ky: int = Query(default=2, ge=1, le=500, description="Số kỳ muốn xem")):

    print(so_ky)
    conn = get_db()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)  # ✅ Fix here

        cur.execute(
            """
            SELECT thu, ngay, db, g1, g2, g3 , db_cnt, gp_cnt
            FROM public.kqm3dp
            WHERE thu IS NOT NULL
            ORDER BY ky DESC
            LIMIT %s
            """,
            (so_ky,),
        )
        rows = cur.fetchall()

        print(len(rows))

        if not rows:
            return {"data": []}

        result = []
        for i, row in enumerate(rows):
            record = {
                "stt": i + 1,
                "thu": row.get("thu", ""),
                "ngay": str(row.get("ngay", "")),
                **split_to_dict("db", row.get("db", ""), 2),
                **split_to_dict("g1", row.get("g1", ""), 4),
                **split_to_dict("g2", row.get("g2", ""), 6),
                **split_to_dict("g3", row.get("g3", ""), 8),
                "db_cnt": str(row.get("db_cnt", "")),
                "gp_cnt": str(row.get("gp_cnt", "")),
            }
            result.append(record)

        return {"data": result}

    finally:
        conn.close()
