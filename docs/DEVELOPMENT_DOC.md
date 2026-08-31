# 🛠️ AiMenu 智能点餐系统 —— 开发文档

> 本文面向**接手开发的工程师**：环境搭建、模块接口契约、数据模型、开发规范与部署。
> 业务背景见 [产品文档](PRODUCT_DOC.md)，设计原理与踩坑见 [综合学习指南](LEARNING_GUIDE.md)。

---

## 目录

1. [环境搭建](#1-环境搭建)
2. [架构与依赖规则](#2-架构与依赖规则)
3. [HTTP 接口契约](#3-http-接口契约)
4. [核心模块 API 参考](#4-核心模块-api-参考)
5. [数据模型](#5-数据模型)
6. [关键链路时序图](#6-关键链路时序图)
7. [配置项说明](#7-配置项说明)
8. [开发规范](#8-开发规范)
9. [测试](#9-测试)
10. [部署](#10-部署)
11. [故障排查速查表](#11-故障排查速查表)

---

## 1. 环境搭建

### 1.1 环境要求

| 组件 | 版本要求 | 用途 |
|---|---|---|
| Python | ≥ 3.10 | 后端 |
| Node.js | ≥ 16（含 npm） | 前端 |
| MySQL | 8.x | 业务数据库 |
| Pinecone 账号 | Serverless 版 | 向量数据库 |
| LLM API Key | OpenAI 兼容协议厂商 | 对话/嵌入 |
| 高德开放平台 Key | Web 服务类型 | 地理编码/路径规划 |

### 1.2 首次搭建流程

```mermaid
flowchart TD
    S["clone 仓库"] --> A["安装依赖<br/>pip install -r requirements.txt<br/>cd ui && npm install"]
    A --> B["配置环境<br/>复制 .env.example → .env<br/>填入全部密钥与数据库密码"]
    B --> C["初始化 MySQL<br/>创建 menu 库 + menu_items 表 + 菜品数据"]
    C --> D["验证数据库<br/>python tools/db_tool.py"]
    D --> E["灌入向量库(首次必须)<br/>运行 pinecone_tool.py 的 upsert"]
    E --> F["启动后端<br/>python run.py → :8000"]
    F --> G["启动前端<br/>cd ui && npm run dev → :3000"]
    G --> H["冒烟验证四件事<br/>/health · 菜品列表 · 对话 · 配送查询"]
```

> ⚠️ 跳过第 5 步（向量灌库）不会报错，但所有菜品推荐回答会退化为"没有找到相关菜品"。

---

## 2. 架构与依赖规则

```mermaid
flowchart TD
    subgraph L1["接口层"]
        API["api/main.py"]
    end
    subgraph L2["服务层"]
        SVC["service/diancan_service.py"]
    end
    subgraph L3["智能体层"]
        AG["agent/assistant.py"]
        MCP["agent/mcp.py（三个 @tool）"]
    end
    subgraph L4["工具层"]
        LLM["llm_tool.py"]
        PC["pinecone_tool.py"]
        DB["db_tool.py"]
        AMAP["amap_tool.py"]
    end
    API --> SVC
    SVC --> AG
    SVC --> DB
    SVC --> AMAP
    AG --> MCP
    AG --> LLM
    MCP --> PC
    MCP --> AMAP
    MCP --> LLM
    PC --> DB
    API -.->|"仅类型 PathInputModel"| AMAP
```

**依赖规则（必须遵守）**：

- 依赖方向**只能自上而下**：接口层 → 服务层 → 智能体/工具层。禁止反向 import，禁止跨层（如 agent 直接 import api）。
- 接口层对工具层的唯一例外是**类型引用**（`PathInputModel`），不得调用其函数。
- service 层函数保持"薄封装"：负责选择并转调下层，不写业务判断逻辑。
- 新增外部依赖（如 Redis、ES）时，在 `tools/` 下新建独立 `xxx_tool.py`，保持一外部系统一文件。

---

## 3. HTTP 接口契约

Base URL：`http://127.0.0.1:8000`（前端经 Vite 代理 `/api/*` 访问，代理会剥掉 `/api` 前缀）。

### 3.1 POST /chat —— 智能对话

| 项 | 说明 |
|---|---|
| 请求体 | `{"query": "推荐素食"}`（`query` 必填，string） |
| 成功响应 | 菜品类：`{"recommendation": "...", "menu_ids": ["5","3"]}`<br>其余：`{"response": "..."}`（`recommendation`/`menu_ids` 为 `null`） |
| 错误 | 422 参数校验失败；业务异常返回 200 + `response` 为兜底文案（不向客户端暴露堆栈） |

**前端消费约定**：优先读 `recommendation`（有值即菜品推荐，用 `menu_ids` 高亮卡片），否则读 `response`，两者皆空显示兜底话术。

### 3.2 POST /delivery —— 配送范围查询

| 项 | 说明 |
|---|---|
| 请求体 | `{"address": "清华大学", "travel_mode": "2"}`（`travel_mode`: `"1"`步行 `"2"`骑行 `"3"`驾车，默认 `"2"`，必须是**字符串**） |
| 成功响应 | `{"success": true, "in_range": true, "distance": 12.3, "formatted_address": "北京市海淀区清华大学", "duration": 1500, "message": "配送地址：…\n配送距离：…", "travel_mode": "2", "input_address": "清华大学"}` |
| 失败语义 | 地址无法解析/路径规划失败：`success=false` + `message` 原因；接口仍返回 200 |

### 3.3 GET /menu/list —— 菜品列表

| 项 | 说明 |
|---|---|
| 成功响应 | `{"success": true, "menu_items": [{...}], "count": 5, "message": "成功查询到5道菜品信息"}` |
| 空数据 | `success=false, menu_items=[], count=0, message="暂无菜品列表可用"`（仍为 200） |

### 3.4 GET /health · GET /healthy —— 健康检查

返回 `{"message": "..."}`。前端 `healthAPI` 使用 `/health`，`/healthy` 为历史保留。

### 3.5 错误码总览

| 状态码 | 触发 | 前端处理 |
|---|---|---|
| 200 | 一切正常（含业务失败，看 `success` 字段） | 按字段渲染 |
| 404 | 路径不存在 | 提示"请求的资源不存在" |
| 422 | Pydantic 校验失败（缺字段/类型错） | 提示"处理中遇到问题" |
| 500 | 未捕获异常 | 提示"稍后再试" |

---

## 4. 核心模块 API 参考

### 4.1 tools/llm_tool.py

```python
call_llm(query: str, system_instruction: str) -> str
```
通用 LLM 调用。配置取自 `DASHSCOPE_API_KEY / DASHSCOPE_API_BASE / DASHSCOPE_MODEL_NAME` 三件套；base_url 自动补 `/v1`。任何业务要调大模型，**统一走这个函数**，不要在业务代码里直接实例化 ChatOpenAI。

### 4.2 tools/db_tool.py

```python
class DataBaseConnection          # 上下文管理器：with 自动建连/释放
def get_menu_items() -> List[Dict[str, Any]]      # 前端展示用结构化列表
def get_all_menu_items() -> str                   # RAG 用：全部菜品拼成多行文本
def test_connection()                             # 连通性自检（SELECT 1）
```
- `get_menu_items()` 已完成展示层加工：辣度数字→文案、`formatted_price`、空值兜底文案。**前端字段需求变化只改这里**。
- 异常策略：查询失败返回 `[]` / 失败字符串，不向上抛。

### 4.3 tools/amap_tool.py

```python
PathInputModel = Literal["1", "2", "3"]           # 对外协议，API 层直接引用该类型
def geocode_address(address: str) -> Dict         # 地址 → {formatted_address, location, success}
def calculate_distance(origin, destination, path_mode_input) -> Dict   # → {distance(米), duration(秒), success}
def check_delivery_range(address: str, path_mode_input=None) -> Dict   # 完整业务判定
```
- `check_delivery_range` 返回两种形态：
  - 成功：`{"status": "success", "in_range": bool, "distance": km, "duration": 秒, "formatted_address": ..., "message": ...}`
  - 失败：`{"status": "fail", "message": ...}`
- 网络层 `safe_request`：自动重试（3 次指数退避）+ SSL 降级 HTTP。

### 4.4 tools/pinecone_tool.py

```python
pinecone_db: PineconeVectorDB                     # 模块级全局单例
def pinecone_input(menu_data=None, clear_existing=True) -> bool   # 菜品数据全量入库
def search_menu_items(query, top_k=2) -> List[str]                # 检索：返回菜品文本列表
def search_menu_items_with_ids(query, top_k=2) -> Dict            # 检索：带 id 与分数
```
`search_menu_items_with_ids` 返回：
```python
{"contents": [菜品文本, ...], "ids": [菜品ID字符串, ...], "scores": [相似度, ...]}
```
**变更嵌入模型必须同步改 `self.dimension`**（bge-m3=1024）；索引维度不匹配时 `initialize_connection` 会自动删旧建新（向量数据需重灌）。

### 4.5 agent/ 层

```python
# assistant.py
chat_with_assistant(query: str) -> Union[str, Dict]
# 返回 str（常规/配送工具结果）或 {"recommendation": str, "menu_ids": list}（菜品工具结果）

# mcp.py（三个 @tool）
general_inquiry.invoke({"query": ..., "context": ""})   # 常规咨询 → str
menu_inquiry.invoke({"query": ...})                     # 菜品咨询 → Dict(recommendation+menu_ids)
delivery_check_tool.invoke({"address": ..., "travel_mode": "2"})  # → str
```
提示词模板在 `prompt/*.txt`，通过 `load_template(name)` 加载；改话术不改代码。

### 4.6 service/diancan_service.py

```python
def smart_chat(query: str)                        # → agent.chat_with_assistant
def get_menu()                                    # → db_tool.get_menu_items
def check_delivery_range(address, model)          # → amap_tool.check_delivery_range
```

---

## 5. 数据模型

### 5.1 MySQL `menu` 库 · `menu_items` 表

| 字段 | 类型（推断） | 说明 |
|---|---|---|
| id | INT, PK, 自增 | 菜品 ID（RAG 中作为 menu_ids 返回给前端） |
| dish_name | VARCHAR | 菜品名称 |
| price | DECIMAL(10,2) | 价格（元） |
| description | VARCHAR/TEXT | 描述，允许空 |
| category | VARCHAR | 分类：川菜/鲁菜/素食…（列表按此排序） |
| spice_level | TINYINT | 0不辣 1微辣 2中辣 3重辣 |
| flavor | VARCHAR | 口味描述 |
| main_ingredients | VARCHAR | 主要食材，逗号分隔 |
| cooking_method | VARCHAR | 烹饪方法 |
| is_vegetarian | TINYINT(0/1) | 是否素食 |
| allergens | VARCHAR | 过敏原，允许空 |
| is_available | TINYINT(0/1) | **在售标记（软下架开关）**，所有查询带 `WHERE is_available=1` |

### 5.2 Pinecone 索引 `menu-item-index`

| 属性 | 值 |
|---|---|
| dimension | 1024（由 `EMBEDDING_MODEL_NAME=bge-m3` 决定） |
| metric | cosine |
| vector id | 行号字符串（"1","2"…，全量重建时重新生成） |
| metadata | `content`(原文) · `line_number` · `dish_id`(待改为正则提取的真实ID) · `type="menu_item"` |

---

## 6. 关键链路时序图

### 6.1 POST /delivery（含外部服务两次调用）

```mermaid
sequenceDiagram
    actor U as 用户
    participant F as App.vue
    participant B as FastAPI main.py
    participant S as service 层
    participant A as amap_tool
    participant G as 高德API
    U->>F: 输入地址 + 选择出行方式
    F->>B: POST /api/delivery {address, travel_mode}
    Note over B: DeliveryRequest 校验<br/>travel_mode 必须是 "1"/"2"/"3"
    B->>S: check_delivery_range(address, travel_mode)
    S->>A: check_delivery_range(...)
    A->>G: ① 地理编码 /v3/geocode/geo
    G-->>A: 格式化地址 + 经纬度
    alt 地址解析失败
        A-->>S: {status:"fail", message}
        S-->>B: 同上
        B-->>F: success=false + 原因文案
    end
    A->>G: ② 路径规划 /v5/direction/{walking|electrobike|driving}
    G-->>A: distance(米) + duration(秒)
    A->>A: distance ≤ DELIVERY_RADIUS ?
    A-->>S: {status:"success", in_range, distance, duration, ...}
    S-->>B: 同上
    B->>B: 封装 DeliveryResponse（8 字段必须完整）
    B-->>F: 200 JSON
    F-->>U: 展示 ✓可配送/✗超范围 + 距离时间
```

> 每次对高德的外呼都经过 `safe_request`：Retry(3 次指数退避) + SSL 异常自动降级 HTTP。

### 6.2 POST /chat

完整时序（意图分析 → RAG 检索 → 生成）见 [README 架构一览](../README.md#️-架构一览) 与 [学习指南 §4](LEARNING_GUIDE.md#4-请求全链路一次对话是怎么流转的)，此处不重复。

---

## 7. 配置项说明

全部配置经 `.env` 注入（模板见 `.env.example`），代码中只允许 `os.getenv()` 读取：

| 变量 | 所属模块 | 说明 |
|---|---|---|
| `AMAP_API_KEY` | amap_tool | 高德 Web 服务 key，缺失时启动即报错（快速失败） |
| `MERCHANT_LONGITUDE / MERCHANT_LATITUDE` | amap_tool | 餐厅坐标（配送起点） |
| `DELIVERY_RADIUS` | amap_tool | 配送半径，**单位：米**（int） |
| `DEFAULT_PATH_MODE` | amap_tool | 出行方式默认值 `"1"/"2"/"3"` |
| `DASHSCOPE_API_KEY` | llm_tool + pinecone_tool | LLM 与嵌入共用的 key |
| `DASHSCOPE_API_BASE` | 同上 | **必须含 `/v1`**（代码有自动补全兜底） |
| `DASHSCOPE_MODEL_NAME` | llm_tool | **对话**模型名 |
| `EMBEDDING_MODEL_NAME` | pinecone_tool | **嵌入**模型名（改型号需重建索引+重灌数据） |
| `PINECONE_API_KEY / PINECONE_ENV` | pinecone_tool | 向量库凭证与区域 |
| `MYSQL_HOST/PORT/USER_NAME/USER_PASSWORD/DB_NAME` | db_tool | 数据库连接五件套 |

---

## 8. 开发规范

### 8.1 代码风格（沿用现有约定）

- 注释与日志使用中文；注释解释**为什么**而非逐句翻译代码
- 函数职责单一；对外函数写 docstring（Args/Returns）
- 类型注解：对外接口必须有（`List[Dict[str, Any]]`、`Literal` 等）

### 8.2 密钥安全（红线）

1. **任何密钥不得出现在源码**——包括 `os.getenv("KEY", "默认值")` 的默认值参数，默认值只能是 `None`
2. `.env` 永不入库（已被 .gitignore 覆盖，提交前 `git status` 确认）
3. 曾提交到任何远程的 key 一律视为泄露，立即重置

### 8.3 日志规范

```python
import logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
```
- 关键外部调用（DB/地图/LLM/向量库）成功与失败都要打点
- `logger.error` **必须带原因**：`f"...失败,原因:{e}"`——禁止只打"操作失败"不带上下文
- 对外返回给用户的 message 与日志分开：日志带技术细节，用户话术友好化

### 8.4 异常处理约定

- 工具层：捕获后返回失败标记（`[]`/`{"status":"fail"}`）或抛 `ToolException`，不打断进程
- 接口层：`except` 分支必须返回**字段完整**的 Pydantic 模型（错误路径也是契约）

### 8.5 Git 约定

- 提交信息：`类型: 中文描述`，类型用 `init / feat / fix / docs / refactor`
- 分支：`main` 单分支演进（课程项目）；多人协作时按功能开分支
- 提交前：确认 `.env`、`node_modules` 等不在暂存区

---

## 9. 测试

现状：少量练习型测试（`tools/db_tool.py::test_connection`），无系统化测试。

运行方式：
```bash
pytest tools/db_tool.py::test_connection   # 只会执行 test_* 函数
python tools/db_tool.py                    # 普通运行才会执行 __main__ 块
```

**建议补充的测试**（按性价比排序）：
1. 意图路由单测：mock `call_llm` 返回固定 JSON，断言工具选择正确（含坏 JSON 重试与兜底）
2. `_clean_json_response` 纯函数单测：markdown 包裹/前后杂质/标准 JSON 三类输入
3. `check_delivery_range` 边界：distance 恰等于 DELIVERY_RADIUS
4. 接口测试：FastAPI `TestClient` + 依赖 mock，校验 422/200 契约

---

## 10. 部署

### 开发态（当前形态）

```
python run.py      # uvicorn 单进程, 127.0.0.1:8000
npm run dev        # vite dev server, :3000, 承担反向代理
```

### 生产化改造清单

| 项 | 方案 |
|---|---|
| 前端 | `npm run build` → 产物 `ui/dist/`，由 Nginx 托管静态资源 |
| 反向代理 | Nginx 接管 Vite 的角色：`location /api/ { proxy_pass http://127.0.0.1:8000/; }` |
| 后端进程 | `uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 2`（Linux 可用 gunicorn + uvicorn worker），配合 systemd 守护 |
| 鉴权 | 上线前必须补：接口加 API Key 或接入用户体系 |
| CORS | 前后端同域部署时无需处理；跨域部署再加 CORSMiddleware |
| 密钥管理 | 生产用环境变量注入（容器/密钥管理服务），仍禁止写入镜像 |

---

## 11. 故障排查速查表

| 症状 | 大概率原因 | 处置 |
|---|---|---|
| `ModuleNotFoundError: No module named 'xxx'` | 启动目录不对 / import 路径与目录结构不符 | 从项目根目录 `python run.py` 启动 |
| dotenv 刷屏 `could not parse statement` | `.env` 用了 `;` 注释（只认 `#`） | 改用 `#` |
| 嵌入请求 401 InvalidApiKey | key 与厂商 SDK 协议不匹配 | 确认走 OpenAI 兼容客户端 + 正确 base_url |
| `向量值不存在或者维度不匹配` | 嵌入模型与索引 dimension 不一致 | 改 `EMBEDDING_MODEL_NAME` 后让系统自动重建索引，再重灌数据 |
| 对话接口 404 | 后端未重启（跑的旧代码） | 重启 `python run.py` |
| 菜品列表为空但无报错 | MySQL 密码错 / 表无数据 / 全部被软下架 | 看启动日志 `Access denied`；查 `is_available` |
| 检索永远"没有找到相关菜品" | 首次部署漏了向量灌库 | 执行 `pinecone_tool.py` 的 upsert |
| `npm run dev` 报 `ERR_MODULE_NOT_FOUND` | node_modules 损坏 | `rm -rf node_modules && npm install` |
| pytest 没有执行演示代码 | pytest 只收集 `test_*`，不执行 `__main__` | 用普通 Python 配置运行 |

> 以上各条的原理详解与真实案例见 [综合学习指南 §12 踩坑实录](LEARNING_GUIDE.md#12-踩坑实录重点阅读)。
