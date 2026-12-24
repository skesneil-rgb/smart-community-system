"""
<<<<<<< HEAD
routes.py — FastAPI RESTful API 路由層 (APIRouter)
==================================================
負責人員：曾仕杰 (C114156230)
模組職責：
1. 使用 FastAPI APIRouter 定義包裹、訪客與儀表板統計的完整 CRUD Endpoint。
2. 整合 Pydantic 請求驗證、State 狀態模式檢查與 Observer 自動通知。
3. 透過 HTTPException 統一回傳清楚的 HTTP 狀態碼（404 查無資料、400 非法狀態轉換）。
"""

=======
routes.py - FastAPI RESTful API 路由層 (APIRouter)
============================================================
負責人員：曾仕杰 (C114156230)
分支名稱：feat/api-routes-tests
模組職責：
1. 使用 FastAPI APIRouter 定義包裹、訪客與儀表板統計的完整 CRUD Endpoint。
2. 整合 Pydantic 請求驗證、State 狀態模式檢查與 Observer 自動通知。
3. 透過 HTTPException 統一回傳清楚的 HTTP 狀態碼 (404 查無資料、400 非法狀態轉換)。
測試狀態：搭配 test_api.py 執行 10 項自動化測試，結果 100% PASS。
"""


>>>>>>> origin/main
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query, status

from models import (
    CommunityDatabase,
    NotificationOut,
    ParcelCreate,
    ParcelOut,
    ParcelStatusUpdate,
    VisitorCreate,
    VisitorOut,
    VisitorUpdate,
    db as default_db,
)
from patterns import (
    CommunityEventBus,
    InvalidStateTransitionError,
    ParcelStateMachine,
    VisitorStateMachine,
    build_event_bus,
    compute_dashboard_metrics,
    enrich_parcel,
    enrich_visitor,
    filter_and_sort_parcels,
)


def create_api_router(
    database: Optional[CommunityDatabase] = None,
    event_bus: Optional[CommunityEventBus] = None,
) -> APIRouter:
    """
    建立並回傳 API 路由器。
    支援依賴注入自訂資料庫（方便自動化測試隔離測試資料）。
    """
    active_db = database or default_db
    bus = event_bus or build_event_bus(active_db)

    router = APIRouter(prefix="/api")

    # =========================================================================
    # 一、包裹管理 API (Parcels CRUD)
    # =========================================================================

    @router.get("/parcels", response_model=List[ParcelOut], tags=["包裹管理 (Parcels)"], summary="取得包裹列表")
    def get_parcels(
        keyword: str = Query(default="", description="依房號、姓名或取件碼搜尋"),
        parcel_status: str = Query(default="", alias="status", description="狀態篩選：arrived / notified / picked_up"),
        only_overdue: bool = Query(default=False, description="是否僅顯示逾期（>=3天）未領包裹"),
        sort_by: str = Query(default="newest", description="排序方式：newest（最新）或 overdue（逾期優先）"),
    ) -> List[Dict[str, Any]]:
        raw_list = active_db.list_parcels()
        return filter_and_sort_parcels(
            raw_list,
            unit_keyword=keyword,
            status=parcel_status,
            only_overdue=only_overdue,
            sort_by=sort_by,
        )

    @router.get("/parcels/{parcel_id}", response_model=ParcelOut, tags=["包裹管理 (Parcels)"], summary="取得單筆包裹資料")
    def get_parcel_by_id(parcel_id: int) -> Dict[str, Any]:
        record = active_db.get_parcel(parcel_id)
        if not record:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"找不到編號為 {parcel_id} 的包裹")
        return enrich_parcel(record)

    @router.post(
        "/parcels",
        response_model=ParcelOut,
        status_code=status.HTTP_201_CREATED,
        tags=["包裹管理 (Parcels)"],
        summary="新增包裹入庫登記",
    )
    def create_parcel(payload: ParcelCreate) -> Dict[str, Any]:
        created = active_db.create_parcel(payload)
        # 透過 Observer 觀察者模式自動通知住戶 App
        bus.notify("PARCEL_ARRIVED", created["unit_number"], created)
        return enrich_parcel(created)

    @router.patch(
        "/parcels/{parcel_id}/status",
        response_model=ParcelOut,
        tags=["包裹管理 (Parcels)"],
        summary="更新包裹狀態（通知／簽收）",
    )
    def transition_parcel_status(parcel_id: int, payload: ParcelStatusUpdate) -> Dict[str, Any]:
        record = active_db.get_parcel(parcel_id)
        if not record:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"找不到編號為 {parcel_id} 的包裹")

        # 透過 State 狀態模式驗證狀態轉換是否合法
        machine = ParcelStateMachine(record["status"])
        try:
            next_state = machine.apply(payload.action)
        except InvalidStateTransitionError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        updated = active_db.update_parcel_status(parcel_id, next_state.code)
        assert updated is not None

        event_name = "PARCEL_NOTIFIED" if payload.action == "notify" else "PARCEL_PICKED_UP"
        bus.notify(event_name, updated["unit_number"], {**updated, "operator": payload.operator})
        return enrich_parcel(updated)

    @router.delete("/parcels/{parcel_id}", tags=["包裹管理 (Parcels)"], summary="刪除包裹紀錄")
    def delete_parcel(parcel_id: int) -> Dict[str, Any]:
        deleted = active_db.delete_parcel(parcel_id)
        if not deleted:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"找不到編號為 {parcel_id} 的包裹")
        return {"message": f"包裹 #{parcel_id} 已成功刪除", "deleted_id": parcel_id}

    # =========================================================================
    # 二、訪客通行管理 API (Visitors CRUD)
    # =========================================================================

    @router.get("/visitors", response_model=List[VisitorOut], tags=["訪客管理 (Visitors)"], summary="取得訪客列表")
    def get_visitors(
        visitor_status: str = Query(default="", alias="status", description="狀態篩選：reserved / checked_in / checked_out"),
        keyword: str = Query(default="", description="依訪客姓名、房號或通行碼搜尋"),
    ) -> List[Dict[str, Any]]:
        enriched = [enrich_visitor(v) for v in active_db.list_visitors()]
        if visitor_status:
            enriched = list(filter(lambda v: v["status"] == visitor_status, enriched))
        if keyword:
            kw = keyword.strip().lower()
            enriched = list(
                filter(
                    lambda v: kw in v["visitor_name"].lower()
                    or kw in v["host_unit"].lower()
                    or kw in v["pass_code"].lower(),
                    enriched,
                )
            )
        return enriched

    @router.get("/visitors/{visitor_id}", response_model=VisitorOut, tags=["訪客管理 (Visitors)"], summary="取得單筆訪客資料")
    def get_visitor_by_id(visitor_id: int) -> Dict[str, Any]:
        record = active_db.get_visitor(visitor_id)
        if not record:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"找不到編號為 {visitor_id} 的訪客")
        return enrich_visitor(record)

    @router.post(
        "/visitors",
        response_model=VisitorOut,
        status_code=status.HTTP_201_CREATED,
        tags=["訪客管理 (Visitors)"],
        summary="新增訪客預約／登記",
    )
    def create_visitor(payload: VisitorCreate) -> Dict[str, Any]:
        created = active_db.create_visitor(payload)
        bus.notify("VISITOR_RESERVED", created["host_unit"], created)
        return enrich_visitor(created)

    @router.put("/visitors/{visitor_id}", response_model=VisitorOut, tags=["訪客管理 (Visitors)"], summary="更新訪客資料或進出狀態")
    def update_visitor(visitor_id: int, payload: VisitorUpdate) -> Dict[str, Any]:
        record = active_db.get_visitor(visitor_id)
        if not record:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"找不到編號為 {visitor_id} 的訪客")

        next_status_code: Optional[str] = None
        if payload.action:
            machine = VisitorStateMachine(record["status"])
            try:
                next_state = machine.apply(payload.action)
                next_status_code = next_state.code
            except InvalidStateTransitionError as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        updated = active_db.update_visitor(
            visitor_id,
            new_status=next_status_code,
            purpose=payload.purpose,
            vehicle_plate=payload.vehicle_plate,
        )
        assert updated is not None

        if payload.action == "check_in":
            bus.notify("VISITOR_CHECK_IN", updated["host_unit"], updated)
        elif payload.action == "check_out":
            bus.notify("VISITOR_CHECK_OUT", updated["host_unit"], updated)

        return enrich_visitor(updated)

    @router.delete("/visitors/{visitor_id}", tags=["訪客管理 (Visitors)"], summary="刪除訪客紀錄")
    def delete_visitor(visitor_id: int) -> Dict[str, Any]:
        deleted = active_db.delete_visitor(visitor_id)
        if not deleted:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"找不到編號為 {visitor_id} 的訪客")
        return {"message": f"訪客 #{visitor_id} 已成功刪除", "deleted_id": visitor_id}

    # =========================================================================
    # 三、儀表板統計與觀察者通知日誌 API
    # =========================================================================

    @router.get("/dashboard/summary", tags=["儀表板與通知 (Dashboard)"], summary="取得社區即時統計與逾期清單")
    def get_dashboard_summary() -> Dict[str, Any]:
        parcels = active_db.list_parcels()
        visitors = active_db.list_visitors()
        summary, overdue_list = compute_dashboard_metrics(parcels, visitors)
        notifications = active_db.list_notifications(limit=25)
        return {
            "summary": summary,
            "overdue_parcels": overdue_list,
            "recent_notifications": notifications,
        }

    @router.get(
        "/notifications",
        response_model=List[NotificationOut],
        tags=["儀表板與通知 (Dashboard)"],
        summary="取得觀察者通知日誌",
    )
    def get_notifications(limit: int = Query(default=30, ge=1, le=100)) -> List[Dict[str, Any]]:
        return active_db.list_notifications(limit=limit)

    return router
