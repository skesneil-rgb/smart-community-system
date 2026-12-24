"""
models.py — 資料驗證模型 (Pydantic) 與 SQLite 資料存取層
=======================================================
負責人員：姚承廷 (C114156213)
模組職責：
1. 使用 Pydantic BaseModel 定義包裹、訪客與通知日誌的輸入／輸出資料格式與欄位驗證。
2. 封裝 SQLite 資料庫操作類別 CommunityDatabase，提供完整 CRUD 與統計查詢。
3. 系統初次啟動時自動建立資料表與範例種子資料，方便展示與測試。
"""

from __future__ import annotations

import os
import random
import sqlite3
import string
from datetime import datetime, timedelta
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


# =============================================================================
# 一、Pydantic 資料模型（輸入／輸出驗證）
# =============================================================================

ParcelStatus = Literal["arrived", "notified", "picked_up"]
VisitorStatus = Literal["reserved", "checked_in", "checked_out"]


class ParcelCreate(BaseModel):
    """新增包裹入庫之請求模型。"""

    recipient_name: str = Field(..., min_length=1, max_length=50, description="收件住戶姓名", examples=["王小明"])
    unit_number: str = Field(..., min_length=2, max_length=20, description="住戶房號（例如 A棟-5F-2）", examples=["A棟-5F-2"])
    courier: str = Field(..., min_length=1, max_length=40, description="物流業者名稱", examples=["黑貓宅急便"])
    tracking_number: str = Field(..., min_length=4, max_length=40, description="物流追蹤單號", examples=["TCAT-20261201-01"])
    parcel_type: Literal["一般包裹", "生鮮冷藏", "掛號信件", "大型物件"] = Field(
        default="一般包裹", description="包裹類型"
    )
    notes: Optional[str] = Field(default="", max_length=200, description="備註事項")

    @field_validator("recipient_name", "unit_number", "courier", "tracking_number")
    @classmethod
    def strip_not_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("欄位不可為空白字元")
        return cleaned


class ParcelStatusUpdate(BaseModel):
    """更新包裹狀態之請求模型（搭配 State 設計模式驗證）。"""

    action: Literal["notify", "pickup"] = Field(
        ..., description="狀態轉換動作：notify（通知住戶）或 pickup（住戶簽收領取）"
    )
    operator: str = Field(default="值班警衛", min_length=1, max_length=30, description="操作人員")


class ParcelOut(BaseModel):
    """包裹回應資料模型。"""

    id: int
    recipient_name: str
    unit_number: str
    courier: str
    tracking_number: str
    parcel_type: str
    pickup_code: str
    status: ParcelStatus
    status_label: str
    arrived_at: str
    updated_at: str
    overdue_days: int
    is_overdue: bool
    notes: str


class VisitorCreate(BaseModel):
    """新增訪客預約／現場登記之請求模型。"""

    visitor_name: str = Field(..., min_length=1, max_length=50, description="訪客姓名", examples=["林佳穎"])
    phone: str = Field(..., min_length=8, max_length=20, description="聯絡電話", examples=["0912-345-678"])
    host_unit: str = Field(..., min_length=2, max_length=20, description="拜訪房號", examples=["B棟-8F-1"])
    purpose: Literal["親友拜訪", "廠商維修", "外送／搬家", "看屋洽公", "其他"] = Field(
        default="親友拜訪", description="來訪事由"
    )
    vehicle_plate: Optional[str] = Field(default="", max_length=20, description="車牌號碼（選填）")

    @field_validator("visitor_name", "phone", "host_unit")
    @classmethod
    def strip_not_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("欄位不可為空白字元")
        return cleaned


class VisitorUpdate(BaseModel):
    """更新訪客資料或切換進出狀態之請求模型。"""

    action: Optional[Literal["check_in", "check_out"]] = Field(
        default=None, description="狀態轉換動作：check_in（入場簽到）或 check_out（離場簽退）"
    )
    purpose: Optional[Literal["親友拜訪", "廠商維修", "外送／搬家", "看屋洽公", "其他"]] = None
    vehicle_plate: Optional[str] = Field(default=None, max_length=20)
    operator: str = Field(default="值班警衛", min_length=1, max_length=30)


class VisitorOut(BaseModel):
    """訪客回應資料模型。"""

    id: int
    visitor_name: str
    phone: str
    host_unit: str
    purpose: str
    vehicle_plate: str
    pass_code: str
    status: VisitorStatus
    status_label: str
    created_at: str
    check_in_at: Optional[str]
    check_out_at: Optional[str]


class NotificationOut(BaseModel):
    """觀察者模式產生之通知日誌回應模型。"""

    id: int
    channel: str
    event_type: str
    target_unit: str
    message: str
    created_at: str


# =============================================================================
# 二、共用輔助函式
# =============================================================================

def generate_code(prefix: str, length: int = 6) -> str:
    """產生隨機取件碼或訪客通行碼。"""
    digits = "".join(random.choices(string.digits, k=length))
    return f"{prefix}-{digits}"


def now_iso() -> str:
    """回傳格式化的當前本地時間字串（YYYY-MM-DD HH:MM:SS）。"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# =============================================================================
# 三、SQLite 資料存取類別 (Repository Pattern)
# =============================================================================

class CommunityDatabase:
    """封裝智慧社區 SQLite 資料庫所有 CRUD 操作的類別。"""

    def __init__(self, db_path: str = "community.db") -> None:
        self.db_path = db_path
        self._init_tables()
        self._seed_demo_data_if_empty()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_tables(self) -> None:
        """初始化包裹、訪客與通知日誌三張資料表。"""
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS parcels (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    recipient_name TEXT NOT NULL,
                    unit_number TEXT NOT NULL,
                    courier TEXT NOT NULL,
                    tracking_number TEXT NOT NULL,
                    parcel_type TEXT NOT NULL,
                    pickup_code TEXT NOT NULL,
                    status TEXT NOT NULL,
                    arrived_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    notes TEXT DEFAULT ''
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS visitors (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    visitor_name TEXT NOT NULL,
                    phone TEXT NOT NULL,
                    host_unit TEXT NOT NULL,
                    purpose TEXT NOT NULL,
                    vehicle_plate TEXT DEFAULT '',
                    pass_code TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    check_in_at TEXT,
                    check_out_at TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS notifications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    channel TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    target_unit TEXT NOT NULL,
                    message TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def _seed_demo_data_if_empty(self) -> None:
        """若資料庫為空，自動寫入示範資料，讓系統啟動即可體驗完整流程。"""
        with self._connect() as conn:
            parcel_count = conn.execute("SELECT COUNT(*) FROM parcels").fetchone()[0]
            if parcel_count > 0:
                return

            now = datetime.now()
            fmt = "%Y-%m-%d %H:%M:%S"

            demo_parcels = [
                (
                    "陳建宏", "A棟-3F-1", "黑貓宅急便", "TCAT-992014", "生鮮冷藏",
                    "PK-482910", "notified",
                    (now - timedelta(days=4, hours=2)).strftime(fmt),
                    (now - timedelta(days=4, hours=1)).strftime(fmt),
                    "請放管理室冰箱，已逾期請再次提醒",
                ),
                (
                    "林淑芬", "B棟-7F-2", "新竹物流", "HCT-771205", "一般包裹",
                    "PK-319044", "arrived",
                    (now - timedelta(hours=3)).strftime(fmt),
                    (now - timedelta(hours=3)).strftime(fmt),
                    "外箱完整",
                ),
                (
                    "張家瑋", "A棟-12F-1", "中華郵政", "POST-558291", "掛號信件",
                    "PK-604712", "notified",
                    (now - timedelta(days=1, hours=5)).strftime(fmt),
                    (now - timedelta(days=1, hours=4)).strftime(fmt),
                    "重要銀行掛號",
                ),
                (
                    "黃詩涵", "C棟-5F-3", "蝦皮店到宅", "SPX-308192", "大型物件",
                    "PK-891205", "picked_up",
                    (now - timedelta(days=2)).strftime(fmt),
                    (now - timedelta(days=1)).strftime(fmt),
                    "住戶本人已憑取件碼簽收",
                ),
            ]
            conn.executemany(
                """
                INSERT INTO parcels (
                    recipient_name, unit_number, courier, tracking_number,
                    parcel_type, pickup_code, status, arrived_at, updated_at, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                demo_parcels,
            )

            demo_visitors = [
                (
                    "李宗翰", "0918-223-456", "A棟-3F-1", "廠商維修", "ABC-8821",
                    "VS-774102", "checked_in",
                    (now - timedelta(hours=2)).strftime(fmt),
                    (now - timedelta(hours=1, minutes=45)).strftime(fmt),
                    None,
                ),
                (
                    "周雅婷", "0932-887-123", "B棟-7F-2", "親友拜訪", "",
                    "VS-552019", "reserved",
                    (now - timedelta(minutes=40)).strftime(fmt),
                    None,
                    None,
                ),
                (
                    "吳明哲", "0955-612-908", "C棟-2F-1", "外送／搬家", "KLM-3310",
                    "VS-198234", "checked_out",
                    (now - timedelta(hours=5)).strftime(fmt),
                    (now - timedelta(hours=4, minutes=50)).strftime(fmt),
                    (now - timedelta(hours=3, minutes=30)).strftime(fmt),
                ),
            ]
            conn.executemany(
                """
                INSERT INTO visitors (
                    visitor_name, phone, host_unit, purpose, vehicle_plate,
                    pass_code, status, created_at, check_in_at, check_out_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                demo_visitors,
            )

            demo_notifications = [
                (
                    "住戶App推播", "PARCEL_OVERDUE", "A棟-3F-1",
                    "【逾期提醒】陳建宏住戶您好，生鮮冷藏包裹（取件碼 PK-482910）已超過 3 天未領取，請儘速至管理室領取。",
                    (now - timedelta(hours=1)).strftime(fmt),
                ),
                (
                    "警衛室安全日誌", "VISITOR_CHECK_IN", "A棟-3F-1",
                    "訪客李宗翰（廠商維修，車牌 ABC-8821）已憑通行碼 VS-774102 完成入場簽到。",
                    (now - timedelta(hours=1, minutes=45)).strftime(fmt),
                ),
            ]
            conn.executemany(
                """
                INSERT INTO notifications (channel, event_type, target_unit, message, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                demo_notifications,
            )
            conn.commit()

    # -------------------- 包裹 CRUD --------------------

    def list_parcels(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM parcels ORDER BY id DESC").fetchall()
            return [dict(r) for r in rows]

    def get_parcel(self, parcel_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM parcels WHERE id = ?", (parcel_id,)).fetchone()
            return dict(row) if row else None

    def create_parcel(self, payload: ParcelCreate) -> Dict[str, Any]:
        ts = now_iso()
        pickup_code = generate_code("PK")
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO parcels (
                    recipient_name, unit_number, courier, tracking_number,
                    parcel_type, pickup_code, status, arrived_at, updated_at, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload.recipient_name,
                    payload.unit_number,
                    payload.courier,
                    payload.tracking_number,
                    payload.parcel_type,
                    pickup_code,
                    "arrived",
                    ts,
                    ts,
                    payload.notes or "",
                ),
            )
            conn.commit()
            return self.get_parcel(cursor.lastrowid)  # type: ignore[return-value]

    def update_parcel_status(self, parcel_id: int, new_status: str) -> Optional[Dict[str, Any]]:
        ts = now_iso()
        with self._connect() as conn:
            conn.execute(
                "UPDATE parcels SET status = ?, updated_at = ? WHERE id = ?",
                (new_status, ts, parcel_id),
            )
            conn.commit()
        return self.get_parcel(parcel_id)

    def delete_parcel(self, parcel_id: int) -> bool:
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM parcels WHERE id = ?", (parcel_id,))
            conn.commit()
            return cursor.rowcount > 0

    # -------------------- 訪客 CRUD --------------------

    def list_visitors(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM visitors ORDER BY id DESC").fetchall()
            return [dict(r) for r in rows]

    def get_visitor(self, visitor_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM visitors WHERE id = ?", (visitor_id,)).fetchone()
            return dict(row) if row else None

    def create_visitor(self, payload: VisitorCreate) -> Dict[str, Any]:
        ts = now_iso()
        pass_code = generate_code("VS")
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO visitors (
                    visitor_name, phone, host_unit, purpose, vehicle_plate,
                    pass_code, status, created_at, check_in_at, check_out_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload.visitor_name,
                    payload.phone,
                    payload.host_unit,
                    payload.purpose,
                    (payload.vehicle_plate or "").strip().upper(),
                    pass_code,
                    "reserved",
                    ts,
                    None,
                    None,
                ),
            )
            conn.commit()
            return self.get_visitor(cursor.lastrowid)  # type: ignore[return-value]

    def update_visitor(
        self,
        visitor_id: int,
        new_status: Optional[str] = None,
        purpose: Optional[str] = None,
        vehicle_plate: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        existing = self.get_visitor(visitor_id)
        if not existing:
            return None

        status_val = new_status or existing["status"]
        purpose_val = purpose or existing["purpose"]
        plate_val = existing["vehicle_plate"] if vehicle_plate is None else vehicle_plate.strip().upper()
        check_in_at = existing["check_in_at"]
        check_out_at = existing["check_out_at"]

        if new_status == "checked_in":
            check_in_at = now_iso()
        elif new_status == "checked_out":
            check_out_at = now_iso()

        with self._connect() as conn:
            conn.execute(
                """
                UPDATE visitors
                SET status = ?, purpose = ?, vehicle_plate = ?, check_in_at = ?, check_out_at = ?
                WHERE id = ?
                """,
                (status_val, purpose_val, plate_val, check_in_at, check_out_at, visitor_id),
            )
            conn.commit()
        return self.get_visitor(visitor_id)

    def delete_visitor(self, visitor_id: int) -> bool:
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM visitors WHERE id = ?", (visitor_id,))
            conn.commit()
            return cursor.rowcount > 0

    # -------------------- 通知日誌 (Observer 持久化) --------------------

    def add_notification(self, channel: str, event_type: str, target_unit: str, message: str) -> Dict[str, Any]:
        ts = now_iso()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO notifications (channel, event_type, target_unit, message, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (channel, event_type, target_unit, message, ts),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM notifications WHERE id = ?", (cursor.lastrowid,)).fetchone()
            return dict(row)

    def list_notifications(self, limit: int = 30) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM notifications ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]


# 預設全域資料庫實例（測試時可替換為獨立測試資料庫）
DEFAULT_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "community.db")
db = CommunityDatabase(DEFAULT_DB_PATH)
# 確認 models.py Pydantic 驗證與 SQLite CRUD 模組完成
# ���ӧ� (C114156213) �T�{ Pydantic ���Ҽҫ��P SQLite CRUD ����
