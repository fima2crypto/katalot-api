"""
FastAPI - Vietlott Power 655 Analytics API
==========================================
Cài đặt: pip install fastapi uvicorn psycopg2-binary
Chạy   : uvicorn main:app --reload --port 8000
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from modules.keno.router import router as keno_router
from modules.m3dc.router import router as m3dc_router
from modules.m3dp.router import router as m3dp_router

app = FastAPI(title="Vietlott API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Thay bằng domain Next.js khi production
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(m3dp_router)
app.include_router(m3dc_router)
app.include_router(keno_router)


if __name__ == "__main__":

    import uvicorn

    uvicorn.run("main:app", host="localhost", port=8000, reload=True)
