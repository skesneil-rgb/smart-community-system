# 智慧社區包裹與訪客通行管理系統
> 程式設計(三)期末專題 — **智商二乙 第四組**  
> 題目方向：FastAPI 網頁應用系統 × 智慧社區 (Smart Community) × 設計模式 (State + Observer)

---

## 一、組員與分工

| 姓名 | 學號 | 負責模組與主要工作 | Git 分支建議 |
|---|---|---|---|
| **楊旻祐** | C114156209 | 系統架構設計、主程式整合 (`main.py`)、GitHub 管理與簡報統整 | `main` / `feat/core-setup` |
| **姚承廷** | C114156213 | Pydantic 資料驗證模型與 SQLite 資料存取層 (`models.py`) | `feat/database-models` |
| **楊耕豪** | C114156232 | State 與 Observer 設計模式實作、lambda 統計分析 (`patterns.py`) | `feat/design-patterns` |
| **曾仕杰** | C114156230 | FastAPI RESTful CRUD 路由開發 (`routes.py`) 與自動化測試 (`test_api.py`) | `feat/api-routes-tests` |
| **洪銘邦** | C114156217 | 前端管理室儀表板 (`static/index.html`)、前後端 API 串接與書面報告排版 | `feat/frontend-ui` |

---

## 二、專案架構（1 主程式 + 3 副程式）

```text
smart_community_system/
├── main.py              # 主程式啟動入口（含 if __name__ == "__main__":）
├── models.py            # 副程式 1：Pydantic 輸入輸出驗證模型 + SQLite CRUD 類別
├── patterns.py          # 副程式 2：State 狀態模式 + Observer 觀察者模式 + lambda 分析
├── routes.py            # 副程式 3：FastAPI APIRouter 定義所有 RESTful API
├── static/
│   └── index.html       # 前端管理室操作介面（透過 fetch() 即時呼叫後端 API）
├── test_api.py          # 可重現自動化測試腳本（10 項測試案例）
├── requirements.txt     # Python 相依套件
└── README.md            # 專案說明文件
```

---

## 三、環境安裝與啟動方式

### 1. 安裝相依套件
```bash
pip install -r requirements.txt
```

### 2. 啟動系統（兩種方式擇一）
- **方式一（直接執行主程式入口，推薦）**：
  ```bash
  python main.py
  ```
- **方式二（透過 Uvicorn 熱重載開發模式）**：
  ```bash
  uvicorn main:app --reload --host 127.0.0.1 --port 8000
  ```

### 3. 開啟操作頁面與 API 文件
- 管理室儀表板首頁：`http://127.0.0.1:8000/`
- Swagger UI 互動文件：`http://127.0.0.1:8000/docs`
- ReDoc 規格文件：`http://127.0.0.1:8000/redoc`

> 首次啟動時系統會自動建立 `community.db` 並寫入範例種子資料（包含待領包裹、逾期包裹、在場訪客與歷史通知），開啟首頁即可直接體驗完整操作。

---

## 四、RESTful API 一覽表

| 功能模組 | HTTP 方法 | 路徑 | 說明 |
|---|---|---|---|
| 包裹管理 | `GET` | `/api/parcels` | 取得包裹列表（支援房號/姓名搜尋、狀態篩選、逾期篩選、`lambda` 排序） |
| 包裹管理 | `GET` | `/api/parcels/{parcel_id}` | 取得單筆包裹詳細資訊 |
| 包裹管理 | `POST` | `/api/parcels` | 新增包裹入庫登記（Pydantic 驗證 + Observer 自動通知） |
| 包裹管理 | `PATCH` | `/api/parcels/{parcel_id}/status` | 更新包裹狀態（State 模式控管：`arrived → notified → picked_up`） |
| 包裹管理 | `DELETE` | `/api/parcels/{parcel_id}` | 刪除指定包裹紀錄 |
| 訪客管理 | `GET` | `/api/visitors` | 取得訪客列表（支援狀態與關鍵字篩選） |
| 訪客管理 | `GET` | `/api/visitors/{visitor_id}` | 取得單筆訪客通行資料 |
| 訪客管理 | `POST` | `/api/visitors` | 新增訪客預約登記並核發通行碼 |
| 訪客管理 | `PUT` | `/api/visitors/{visitor_id}` | 更新訪客資料或切換狀態（State 模式：`reserved → checked_in → checked_out`） |
| 訪客管理 | `DELETE` | `/api/visitors/{visitor_id}` | 刪除訪客紀錄 |
| 統計通知 | `GET` | `/api/dashboard/summary` | 取得社區即時統計、各棟分布與逾期包裹清單 |
| 統計通知 | `GET` | `/api/notifications` | 取得 Observer 模式自動產生之通知與安全日誌 |

---

## 五、設計模式與語法應用重點

1. **State 狀態模式 (`patterns.py`)**：
   - 包裹狀態機 `ParcelStateMachine` 管控 `arrived → notified → picked_up`，一旦進入 `picked_up` 終態即阻擋重複簽收並回傳 `HTTP 400`。
   - 訪客狀態機 `VisitorStateMachine` 管控 `reserved → checked_in → checked_out`，禁止未入場直接簽退或離場後再次入場。
2. **Observer 觀察者模式 (`patterns.py`)**：
   - `CommunityEventBus` 掛載 `ResidentAppNotifier`（住戶 App 推播）與 `SecurityAuditLogger`（警衛室安全日誌）。
   - 任何包裹入庫、簽收或訪客進出事件皆會自動廣播給所有觀察者，達到業務邏輯與通知通道的低耦合。
3. **函式 (`def`)、類別 (`class`) 與 `lambda` 運算式**：
   - 透過 `filter(lambda ...)` 篩選逾期未領包裹與目前在場訪客；透過 `sorted(..., key=lambda ...)` 進行時間排序、逾期優先排序與各棟待領包裹排行。

---

## 六、可重現測試方法與執行結果

### 執行指令
```bash
python test_api.py
```

### 測試案例與驗證結果（10/10 PASS）
| 編號 | 測試項目 | 測試輸入 | 預期結果 | 實際結果 |
|---|---|---|---|---|
| TC-01 | 首頁與 API 文件 | `GET /`, `/docs`, `/redoc` | 皆回傳 HTTP 200 | PASS (`200, 200, 200`) |
| TC-02 | 包裹列表與逾期篩選 | `GET /api/parcels?only_overdue=true` | 總數 4 件、逾期 1 件 | PASS |
| TC-03 | 新增包裹 + Observer | `POST /api/parcels`（有效 JSON） | HTTP 201、通知數 +1 | PASS (`201`, 通知 2→3) |
| TC-04 | 查詢單筆包裹 | `GET /api/parcels/{id}` | HTTP 200 且收件人一致 | PASS |
| TC-05 | State 合法轉換 | `PATCH` 依序 `notify` → `pickup` | 狀態依序轉為 `notified` → `picked_up` | PASS |
| TC-06 | State 非法攔截 | 已簽收包裹再次 `PATCH pickup` | 回傳 HTTP 400 終態錯誤 | PASS (`400`) |
| TC-07 | Pydantic 驗證攔截 | 空白姓名與過短單號 `POST` | 回傳 HTTP 422 驗證錯誤 | PASS (`422`) |
| TC-08 | 訪客進出狀態機 | 預約 → 直接簽退(攔截) → 入場 → 離場 | 非法簽退 400，合法流程 200 | PASS |
| TC-09 | 刪除資料與 404 | `DELETE` 後再次 `GET` | 刪除 200、重查 404 | PASS |
| TC-10 | 儀表板即時統計 | `GET /api/dashboard/summary` | 回傳正確統計與棟別分布 | PASS |

<<<<<<< HEAD
---

## 七、GitHub 共同開發協作流程（加分項目指引）

```bash
# 1. 組長初始化倉庫並推送至 GitHub
git init
git add .
git commit -m "chore: 初始化智慧社區包裹與訪客管理系統專案架構"
git branch -M main
git remote add origin https://github.com/<你們的帳號>/smart-community-system.git
git push -u origin main

# 2. 各組員建立專屬功能分支進行開發與提交
git checkout -b feat/database-models   # 姚承廷
git checkout -b feat/design-patterns   # 楊耕豪
git checkout -b feat/api-routes-tests  # 曾仕杰
git checkout -b feat/frontend-ui       # 洪銘邦

# 3. 推送分支並於 GitHub 建立 Pull Request 合併回 main
git push -u origin <分支名稱>
```
=======

>>>>>>> origin/main
