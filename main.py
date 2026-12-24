"""
main.py — 智慧社區包裹與訪客通行管理系統（主程式啟動入口）
==========================================================
班級組別：智商二乙 第四組
負責人員：楊旻祐 (C114156209)
模組職責：
1. 建立並設定 FastAPI 應用程式實例（含 Swagger UI /docs 與 ReDoc /redoc 文件資訊）。
2. 整合副程式模組：models.py（資料層）、patterns.py（設計模式）、routes.py（API 路由）。
3. 掛載前端管理室儀表板 (static/index.html) 並提供 if __name__ == "__main__": 啟動入口。
"""

from __future__ import annotations

import os
from typing import Optional

import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from models import CommunityDatabase
from routes import create_api_router


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")


def create_app(database: Optional[CommunityDatabase] = None) -> FastAPI:
    """建立 FastAPI 應用程式工廠函式，方便主程式啟動與自動化測試重用。"""
    application = FastAPI(
        title="智慧社區包裹與訪客通行管理系統 API",
        description=(
            "程式設計(三)期末專題 — 智商二乙第四組。\n\n"
            "本系統模擬智慧社區管理室日常作業，整合 **State 狀態模式**（嚴格控管包裹簽收與訪客進出流程）"
            "與 **Observer 觀察者模式**（自動推播住戶 App 通知並寫入警衛室安全日誌），"
            "並提供完整的 RESTful CRUD API 與前端管理儀表板。"
        ),
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # 註冊 API 路由（副程式 routes.py）
    application.include_router(create_api_router(database=database))

    # 掛載靜態資源目錄並設定首頁回傳管理室儀表板
    if os.path.isdir(STATIC_DIR):
        application.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @application.get("/", include_in_schema=False)
    def serve_dashboard() -> FileResponse:
        return FileResponse(os.path.join(STATIC_DIR, "index.html"))

    return application


# 供 uvicorn main:app --reload 指令呼叫之應用程式實例
app = create_app()


if __name__ == "__main__":
    print("=" * 64)
    print("  智慧社區包裹與訪客通行管理系統 啟動中...")
    print("  管理室儀表板：http://127.0.0.1:8000/")
    print("  Swagger API ：http://127.0.0.1:8000/docs")
    print("  ReDoc 文件  ：http://127.0.0.1:8000/redoc")
    print("=" * 64)
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=False)
