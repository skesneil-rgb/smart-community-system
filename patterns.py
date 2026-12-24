"""
patterns.py — 設計模式實作 (State 狀態模式 + Observer 觀察者模式) 與業務分析
===========================================================================
負責人員：楊耕豪 (C114156232)
模組職責：
1. 實作 State（狀態模式）：嚴格控管「包裹」與「訪客」的合法狀態轉換，杜絕非法操作。
2. 實作 Observer（觀察者模式）：當社區事件發生時，自動推播至「住戶 App 推播」與「警衛室安全日誌」。
<<<<<<< HEAD
3. 運用 lambda 運算式與高階函式 (filter / sorted / map) 進行逾期包裹篩選、排行與即時統計。
=======
3. 運用 lambda 運算式與高階函式 (filter / sorted) 進行逾期包裹篩選、排行與即時統計。
>>>>>>> origin/main
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Dict, List, Tuple

from models import CommunityDatabase


# =============================================================================
# 一、State 設計模式（狀態模式）— 控管包裹與訪客生命週期
# =============================================================================

class InvalidStateTransitionError(ValueError):
    """當嘗試進行不合法的狀態轉換時拋出之自訂例外。"""


class BaseState(ABC):
    """狀態抽象基底類別（展現 OOP 抽象化與多型）。"""

    code: str
    label: str

    @abstractmethod
    def transition(self, action: str) -> "BaseState":
        """根據動作回傳下一個狀態物件，若動作不合法則拋出 InvalidStateTransitionError。"""


# ---------- 包裹狀態階層：已入庫 (arrived) -> 已通知 (notified) -> 已領取 (picked_up) ----------

class ParcelArrivedState(BaseState):
    code = "arrived"
    label = "已入庫待通知"

    def transition(self, action: str) -> BaseState:
        if action == "notify":
            return ParcelNotifiedState()
        if action == "pickup":
            # 允許住戶直接至櫃台現場領取
            return ParcelPickedUpState()
        raise InvalidStateTransitionError(f"包裹目前為「{self.label}」，不支援動作：{action}")


class ParcelNotifiedState(BaseState):
    code = "notified"
    label = "已通知待領取"

    def transition(self, action: str) -> BaseState:
        if action == "pickup":
            return ParcelPickedUpState()
        if action == "notify":
            # 逾期或再次提醒時仍維持已通知狀態，但可重新觸發推播
            return ParcelNotifiedState()
        raise InvalidStateTransitionError(f"包裹目前為「{self.label}」，不支援動作：{action}")


class ParcelPickedUpState(BaseState):
    code = "picked_up"
    label = "已簽收領取"

    def transition(self, action: str) -> BaseState:
        raise InvalidStateTransitionError(
            f"包裹已為「{self.label}」終態，禁止再次執行「{action}」操作（防止重複領取或誤通知）。"
        )


PARCEL_STATE_MAP: Dict[str, BaseState] = {
    "arrived": ParcelArrivedState(),
    "notified": ParcelNotifiedState(),
    "picked_up": ParcelPickedUpState(),
}


# ---------- 訪客狀態階層：已預約 (reserved) -> 已入場 (checked_in) -> 已離場 (checked_out) ----------

class VisitorReservedState(BaseState):
    code = "reserved"
    label = "已預約待入場"

    def transition(self, action: str) -> BaseState:
        if action == "check_in":
            return VisitorCheckedInState()
        raise InvalidStateTransitionError(
            f"訪客目前為「{self.label}」，必須先辦理入場簽到 (check_in)，不可直接執行 {action}。"
        )


class VisitorCheckedInState(BaseState):
    code = "checked_in"
    label = "社區在場中"

    def transition(self, action: str) -> BaseState:
        if action == "check_out":
            return VisitorCheckedOutState()
        raise InvalidStateTransitionError(
            f"訪客目前為「{self.label}」，已入場不可重複簽到，僅可辦理離場簽退 (check_out)。"
        )


class VisitorCheckedOutState(BaseState):
    code = "checked_out"
    label = "已離場"

    def transition(self, action: str) -> BaseState:
        raise InvalidStateTransitionError(
            f"訪客已為「{self.label}」終態，通行碼已失效，不可再執行 {action}。"
        )


VISITOR_STATE_MAP: Dict[str, BaseState] = {
    "reserved": VisitorReservedState(),
    "checked_in": VisitorCheckedInState(),
    "checked_out": VisitorCheckedOutState(),
}


class ParcelStateMachine:
    """包裹狀態機上下文類別 (Context)，封裝狀態轉換邏輯。"""

    def __init__(self, current_status: str) -> None:
        if current_status not in PARCEL_STATE_MAP:
            raise InvalidStateTransitionError(f"未知的包裹狀態：{current_status}")
        self._state: BaseState = PARCEL_STATE_MAP[current_status]

    @property
    def state(self) -> BaseState:
        return self._state

    def apply(self, action: str) -> BaseState:
        self._state = self._state.transition(action)
        return self._state


class VisitorStateMachine:
    """訪客狀態機上下文類別 (Context)，封裝進出狀態驗證。"""

    def __init__(self, current_status: str) -> None:
        if current_status not in VISITOR_STATE_MAP:
            raise InvalidStateTransitionError(f"未知的訪客狀態：{current_status}")
        self._state: BaseState = VISITOR_STATE_MAP[current_status]

    @property
    def state(self) -> BaseState:
        return self._state

    def apply(self, action: str) -> BaseState:
        self._state = self._state.transition(action)
        return self._state


# =============================================================================
# 二、Observer 設計模式（觀察者模式）— 自動通知住戶與警衛室安全日誌
# =============================================================================

class CommunityObserver(ABC):
    """觀察者抽象介面。"""

    @abstractmethod
    def update(self, event_type: str, target_unit: str, payload: Dict[str, Any]) -> None:
        """當主題發佈事件時被動呼叫。"""


class ResidentAppNotifier(CommunityObserver):
    """觀察者 1：模擬發送「住戶手機 App 推播」並寫入通知中心。"""

    def __init__(self, database: CommunityDatabase) -> None:
        self.database = database

    def update(self, event_type: str, target_unit: str, payload: Dict[str, Any]) -> None:
        if event_type == "PARCEL_ARRIVED":
            msg = (
                f"【新包裹通知】{payload['recipient_name']} 住戶您好，您的 {payload['courier']} "
                f"{payload['parcel_type']}已送達管理室，取件碼：{payload['pickup_code']}。"
            )
        elif event_type == "PARCEL_NOTIFIED":
            msg = (
                f"【領件提醒】{payload['recipient_name']} 住戶您好，提醒您憑取件碼 "
                f"{payload['pickup_code']} 至管理室領取包裹。"
            )
        elif event_type == "PARCEL_PICKED_UP":
            msg = (
                f"【簽收完成】取件碼 {payload['pickup_code']} 包裹已完成領取（經手人：{payload.get('operator', '值班警衛')}）。"
            )
        elif event_type == "VISITOR_RESERVED":
            msg = (
                f"【訪客預約確認】訪客 {payload['visitor_name']}（{payload['purpose']}）已建立預約，"
                f"通行碼：{payload['pass_code']}。"
            )
        elif event_type == "VISITOR_CHECK_IN":
            msg = (
                f"【訪客抵達】您的訪客 {payload['visitor_name']} 已通過門禁進入社區。"
            )
        else:
            return

        self.database.add_notification("住戶App推播", event_type, target_unit, msg)


class SecurityAuditLogger(CommunityObserver):
    """觀察者 2：警衛室安全稽核日誌，記錄所有關鍵進出與異動事件。"""

    def __init__(self, database: CommunityDatabase) -> None:
        self.database = database

    def update(self, event_type: str, target_unit: str, payload: Dict[str, Any]) -> None:
        if event_type == "VISITOR_CHECK_IN":
            plate = payload.get("vehicle_plate") or "無車輛"
            msg = (
                f"訪客 {payload['visitor_name']}（事由：{payload['purpose']}，車牌：{plate}）"
                f"已憑通行碼 {payload['pass_code']} 入場簽到。"
            )
        elif event_type == "VISITOR_CHECK_OUT":
            msg = (
                f"訪客 {payload['visitor_name']}（通行碼：{payload['pass_code']}）已完成離場簽退。"
            )
        elif event_type == "PARCEL_PICKED_UP":
            msg = (
                f"房號 {target_unit} 包裹 {payload['tracking_number']} 已核對取件碼 {payload['pickup_code']} 放行。"
            )
        else:
            return

        self.database.add_notification("警衛室安全日誌", event_type, target_unit, msg)


class CommunityEventBus:
    """事件主題 (Subject)：維護觀察者清單並在事件發生時廣播通知。"""

    def __init__(self) -> None:
        self._observers: List[CommunityObserver] = []

    def attach(self, observer: CommunityObserver) -> None:
        if observer not in self._observers:
            self._observers.append(observer)

    def detach(self, observer: CommunityObserver) -> None:
        if observer in self._observers:
            self._observers.remove(observer)

    def notify(self, event_type: str, target_unit: str, payload: Dict[str, Any]) -> None:
        for observer in self._observers:
            observer.update(event_type, target_unit, payload)


def build_event_bus(database: CommunityDatabase) -> CommunityEventBus:
    """工廠輔助函式：建立並掛載好預設觀察者的事件匯流排。"""
    bus = CommunityEventBus()
    bus.attach(ResidentAppNotifier(database))
    bus.attach(SecurityAuditLogger(database))
    return bus


# =============================================================================
# 三、業務資料強化與 lambda 運算式分析函式
# =============================================================================

<<<<<<< HEAD
OVERDUE_THRESHOLD_DAYS = 3  # 超過 3 天未領取視為逾期包裹
=======
OVERDUE_THRESHOLD_DAYS = 3  # 滿 3 天未領取即視為逾期包裹
>>>>>>> origin/main


def enrich_parcel(raw: Dict[str, Any]) -> Dict[str, Any]:
    """將資料庫原始包裹列轉換為含中文狀態標籤與逾期天數的完整字典。"""
    arrived_dt = datetime.strptime(raw["arrived_at"], "%Y-%m-%d %H:%M:%S")
    elapsed_days = max(0, (datetime.now() - arrived_dt).days)
    is_overdue = raw["status"] != "picked_up" and elapsed_days >= OVERDUE_THRESHOLD_DAYS
    state_obj = PARCEL_STATE_MAP.get(raw["status"], ParcelArrivedState())
    return {
        **raw,
        "status_label": state_obj.label,
        "overdue_days": elapsed_days if raw["status"] != "picked_up" else 0,
        "is_overdue": is_overdue,
    }


def enrich_visitor(raw: Dict[str, Any]) -> Dict[str, Any]:
    """將資料庫原始訪客列轉換為含中文狀態標籤的完整字典。"""
    state_obj = VISITOR_STATE_MAP.get(raw["status"], VisitorReservedState())
    return {
        **raw,
        "status_label": state_obj.label,
    }


def filter_and_sort_parcels(
    parcels: List[Dict[str, Any]],
    unit_keyword: str = "",
    status: str = "",
    only_overdue: bool = False,
    sort_by: str = "newest",
) -> List[Dict[str, Any]]:
    """
    運用 lambda 運算式對包裹進行多條件篩選與排序。
    - filter + lambda：依房號關鍵字、狀態、逾期標記過濾資料
    - sorted + lambda：依最新入庫時間或逾期天數由高到低排序
    """
    enriched = [enrich_parcel(p) for p in parcels]

    if unit_keyword:
        kw = unit_keyword.strip().lower()
        enriched = list(
            filter(
                lambda p: kw in p["unit_number"].lower()
                or kw in p["recipient_name"].lower()
                or kw in p["pickup_code"].lower(),
                enriched,
            )
        )

    if status:
        enriched = list(filter(lambda p: p["status"] == status, enriched))

    if only_overdue:
        enriched = list(filter(lambda p: p["is_overdue"], enriched))

    if sort_by == "overdue":
        return sorted(enriched, key=lambda p: (p["overdue_days"], p["arrived_at"]), reverse=True)
    return sorted(enriched, key=lambda p: p["arrived_at"], reverse=True)


def compute_dashboard_metrics(
    parcels: List[Dict[str, Any]],
    visitors: List[Dict[str, Any]],
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """
    運用 lambda 運算式計算管理室儀表板即時統計數據與各棟待領分布。
    """
    enriched_parcels = [enrich_parcel(p) for p in parcels]
    enriched_visitors = [enrich_visitor(v) for v in visitors]

    # 使用 lambda 篩選未領取、逾期包裹與目前在場訪客
    pending_parcels = list(filter(lambda p: p["status"] != "picked_up", enriched_parcels))
    overdue_parcels = list(filter(lambda p: p["is_overdue"], enriched_parcels))
    active_visitors = list(filter(lambda v: v["status"] == "checked_in", enriched_visitors))
    reserved_visitors = list(filter(lambda v: v["status"] == "reserved", enriched_visitors))

    # 統計各棟別待領包裹數量
    building_counts: Dict[str, int] = {}
    for p in pending_parcels:
        building = p["unit_number"].split("-")[0] if "-" in p["unit_number"] else "其他"
        building_counts[building] = building_counts.get(building, 0) + 1

    # 使用 lambda 依待領數量由多到少排序棟別
    sorted_buildings = sorted(
        [{"building": k, "count": v} for k, v in building_counts.items()],
        key=lambda item: item["count"],
        reverse=True,
    )

    summary = {
        "total_parcels": len(enriched_parcels),
        "pending_parcels": len(pending_parcels),
        "overdue_parcels": len(overdue_parcels),
        "picked_up_parcels": len(enriched_parcels) - len(pending_parcels),
        "active_visitors": len(active_visitors),
        "reserved_visitors": len(reserved_visitors),
        "total_visitors": len(enriched_visitors),
        "building_distribution": sorted_buildings,
    }
    return summary, overdue_parcels
