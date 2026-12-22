"""
test_api.py — 可重現系統功能與設計模式自動化測試腳本
====================================================
負責人員：曾仕杰 (C114156230)
執行指令：python test_api.py
說明：使用獨立暫存 SQLite 資料庫與 FastAPI TestClient，逐項驗證：
  1. 前端首頁、Swagger UI (/docs)、ReDoc (/redoc)
  2. 包裹 CRUD 與 lambda 篩選排序
  3. State 狀態模式（合法轉換與非法轉換攔截）
  4. Observer 觀察者模式（自動寫入通知與安全日誌）
  5. Pydantic 欄位型別與格式驗證
  6. 訪客 CRUD 與進出狀態控管
"""

from __future__ import annotations

import os
import tempfile

from fastapi.testclient import TestClient

from main import create_app
from models import CommunityDatabase


def run_all_tests() -> None:
    temp_dir = tempfile.TemporaryDirectory()
    db_path = os.path.join(temp_dir.name, "test_community.db")
    test_db = CommunityDatabase(db_path)
    app = create_app(database=test_db)
    client = TestClient(app)

    results = []

    def check(test_id: str, name: str, condition: bool, detail: str) -> None:
        status_str = "PASS" if condition else "FAIL"
        results.append((test_id, name, status_str, detail))
        print(f"[{status_str}] {test_id} {name} -> {detail}")
        if not condition:
            raise AssertionError(f"{test_id} {name} failed: {detail}")

    # TC-01：首頁與 API 文件頁
    r_home = client.get("/")
    r_docs = client.get("/docs")
    r_redoc = client.get("/redoc")
    check(
        "TC-01",
        "首頁與 API 自動文件驗證",
        r_home.status_code == 200 and r_docs.status_code == 200 and r_redoc.status_code == 200,
        f"/={r_home.status_code}, /docs={r_docs.status_code}, /redoc={r_redoc.status_code}",
    )

    # TC-02：取得預設種子包裹列表與逾期篩選 (lambda)
    r_list = client.get("/api/parcels")
    r_overdue = client.get("/api/parcels?only_overdue=true&sort_by=overdue")
    check(
        "TC-02",
        "包裹列表查詢與 lambda 逾期篩選",
        r_list.status_code == 200 and len(r_list.json()) == 4 and len(r_overdue.json()) == 1,
        f"總包裹={len(r_list.json())} 件，逾期包裹={len(r_overdue.json())} 件",
    )

    # TC-03：新增包裹入庫 + Observer 自動寫入通知
    before_notifs = len(client.get("/api/notifications").json())
    r_create = client.post(
        "/api/parcels",
        json={
            "recipient_name": "測試住戶",
            "unit_number": "D棟-9F-1",
            "courier": "黑貓宅急便",
            "tracking_number": "TEST-20261204",
            "parcel_type": "一般包裹",
            "notes": "自動化測試包裹",
        },
    )
    created_parcel = r_create.json()
    after_notifs = len(client.get("/api/notifications").json())
    check(
        "TC-03",
        "POST 新增包裹與 Observer 自動推播",
        r_create.status_code == 201 and created_parcel["status"] == "arrived" and after_notifs == before_notifs + 1,
        f"status={r_create.status_code}, id={created_parcel['id']}, pickup_code={created_parcel['pickup_code']}, 通知數 {before_notifs}->{after_notifs}",
    )

    pid = created_parcel["id"]

    # TC-04：GET 單筆包裹
    r_one = client.get(f"/api/parcels/{pid}")
    check(
        "TC-04",
        "GET 單筆包裹查詢",
        r_one.status_code == 200 and r_one.json()["recipient_name"] == "測試住戶",
        f"取得包裹 #{pid} ({r_one.json()['unit_number']})",
    )

    # TC-05：State 狀態模式合法轉換 (arrived -> notified -> picked_up)
    r_notify = client.patch(f"/api/parcels/{pid}/status", json={"action": "notify", "operator": "測試員"})
    r_pickup = client.patch(f"/api/parcels/{pid}/status", json={"action": "pickup", "operator": "測試員"})
    check(
        "TC-05",
        "State 狀態模式合法轉換（通知→簽收）",
        r_notify.status_code == 200
        and r_notify.json()["status"] == "notified"
        and r_pickup.status_code == 200
        and r_pickup.json()["status"] == "picked_up",
        f"arrived -> {r_notify.json()['status']} -> {r_pickup.json()['status']}",
    )

    # TC-06：State 狀態模式攔截重複簽收（非法狀態轉換）
    r_dup = client.patch(f"/api/parcels/{pid}/status", json={"action": "pickup", "operator": "測試員"})
    check(
        "TC-06",
        "State 狀態模式攔截已領包裹重複簽收",
        r_dup.status_code == 400 and "終態" in r_dup.json()["detail"],
        f"HTTP {r_dup.status_code}: {r_dup.json()['detail']}",
    )

    # TC-07：Pydantic 欄位驗證攔截非法輸入
    r_bad = client.post(
        "/api/parcels",
        json={
            "recipient_name": "   ",
            "unit_number": "A",
            "courier": "黑貓",
            "tracking_number": "12",
        },
    )
    check(
        "TC-07",
        "Pydantic 資料驗證攔截格式錯誤",
        r_bad.status_code == 422,
        f"成功攔截非法輸入並回傳 HTTP {r_bad.status_code}",
    )

    # TC-08：訪客預約 → 攔截未入場先簽退 → 合法入場 → 合法離場
    r_v_create = client.post(
        "/api/visitors",
        json={
            "visitor_name": "陳訪客",
            "phone": "0911-222-333",
            "host_unit": "B棟-6F-2",
            "purpose": "親友拜訪",
            "vehicle_plate": "XYZ-9999",
        },
    )
    vid = r_v_create.json()["id"]
    r_v_illegal = client.put(f"/api/visitors/{vid}", json={"action": "check_out"})
    r_v_in = client.put(f"/api/visitors/{vid}", json={"action": "check_in"})
    r_v_out = client.put(f"/api/visitors/{vid}", json={"action": "check_out"})
    check(
        "TC-08",
        "訪客 CRUD 與 State 進出狀態驗證",
        r_v_create.status_code == 201
        and r_v_illegal.status_code == 400
        and r_v_in.status_code == 200
        and r_v_in.json()["status"] == "checked_in"
        and r_v_out.status_code == 200
        and r_v_out.json()["status"] == "checked_out",
        f"預約(201) -> 非法直接簽退攔截(400) -> 入場(checked_in) -> 離場(checked_out)",
    )

    # TC-09：DELETE 刪除包裹與訪客
    r_del_p = client.delete(f"/api/parcels/{pid}")
    r_del_v = client.delete(f"/api/visitors/{vid}")
    r_404 = client.get(f"/api/parcels/{pid}")
    check(
        "TC-09",
        "DELETE 刪除資料與 404 確認",
        r_del_p.status_code == 200 and r_del_v.status_code == 200 and r_404.status_code == 404,
        f"刪除包裹/訪客皆回傳 200，再次查詢回傳 {r_404.status_code}",
    )

    # TC-10：儀表板即時統計 API
    r_dash = client.get("/api/dashboard/summary")
    summary = r_dash.json()["summary"]
    check(
        "TC-10",
        "儀表板統計與棟別分布 API",
        r_dash.status_code == 200 and "building_distribution" in summary and summary["overdue_parcels"] >= 1,
        f"pending={summary['pending_parcels']}, overdue={summary['overdue_parcels']}, active_visitors={summary['active_visitors']}",
    )

    temp_dir.cleanup()
    print("-" * 64)
    print(f"全部 {len(results)} 項自動化測試皆通過 (100% PASS)！")


if __name__ == "__main__":
    run_all_tests()
