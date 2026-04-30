"""
FastAPI - Vietlott Power 655 Analytics API
==========================================
Cài đặt: pip install fastapi uvicorn psycopg2-binary
Chạy   : uvicorn main:app --reload --port 8000
"""

import psycopg2
import psycopg2.extras

# ══════════════════════════════════════════════════════════════
#  CẤU HÌNH DB
# ══════════════════════════════════════════════════════════════
DB_CONFIG = {
    "host": "127.0.0.1",
    "port": 5432,
    "dbname": "katalot",
    "user": "postgres",
    "password": "bin",
}


def get_db():
    try:
        conn = psycopg2.connect(**DB_CONFIG, connect_timeout=3)
        return conn
    except Exception as e:
        print(f"❌ LỖI KẾT NỐI DB: {e}")
        raise e  # Ném lỗi ra để FastAPI biết và dừng lại
