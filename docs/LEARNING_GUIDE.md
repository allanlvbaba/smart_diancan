# 🍽️ AiMenu 智能点餐系统 —— 综合学习指南

> 本指南基于项目源码逐模块编写，既讲"是什么"，也讲"为什么这么设计"，并收录了实际调试中踩过的全部坑。
> 适合：刚接触 LangChain / FastAPI / RAG 的学习者，按章节顺序阅读即可。

---

## 目录

1. [项目概述](#1-项目概述)
2. [技术栈总览](#2-技术栈总览)
3. [目录结构与分层架构](#3-目录结构与分层架构)
4. [请求全链路：一次对话是怎么流转的](#4-请求全链路一次对话是怎么流转的)
5. [工具层详解 tools/](#5-工具层详解-tools)
6. [Agent 层详解 agent/ —— 手写智能体](#6-agent-层详解-agent--手写智能体)
7. [RAG：向量检索菜品推荐](#7-rag向量检索菜品推荐)
8. [服务层与接口层](#8-服务层与接口层)
9. [前端 Vue 3](#9-前端-vue-3)
10. [环境配置 .env](#10-环境配置-env)
11. [启动与联调](#11-启动与联调)
12. [踩坑实录（重点阅读）](#12-踩坑实录重点阅读)
13. [进阶练习建议](#13-进阶练习建议)

---

## 1. 项目概述

一个"餐厅智能客服"完整应用，核心能力三个：

| 能力 | 后端接口 | 背后技术 |
|---|---|---|
| 💬 智能对话（推荐菜品/常规咨询/配送查询） | `POST /chat` | LangChain 工具 + LLM 意图分析 + RAG |
| 🚴 配送范围查询 | `POST /delivery` | 高德地图 API（地理编码 + 路径规划） |
| 🍜 菜品列表展示 | `GET /menu/list` | MySQL 查询 |

技术上一句话概括：**FastAPI 做接口层，手写 Agent 做意图路由，LLM + Pinecone 向量检索做菜品推荐，高德 API 做配送判断，Vue3 做前端**。

---

## 2. 技术栈总览

```
后端
├── Web框架        FastAPI + Uvicorn（异步、自动生成 /docs 接口文档）
├── 数据校验       Pydantic v2（BaseModel 运行时类型校验）
├── 大模型框架     LangChain（@tool 工具定义、ChatOpenAI、LCEL 链式调用）
├── LLM 接入       OpenAI 兼容协议（SiliconFlow / DashScope 均可，换 base_url 即换厂商）
├── 向量数据库     Pinecone（Serverless，cosine 相似度）
├── 嵌入模型       BAAI/bge-m3（1024 维，中文效果好）
├── 关系数据库     MySQL（mysql-connector-python，字典游标）
├── 地图服务       高德 Web 服务 API（地理编码 /v3/geocode/geo + 路径规划 /v5/direction/*）
└── 配置管理       python-dotenv（.env 文件加载环境变量）

前端
├── 框架           Vue 3（Composition API）
├── UI 组件库      Element Plus
├── HTTP 客户端    Axios
└── 构建工具       Vite（dev server 代理解决跨域）
```

**一个关键认知：LLM 厂商的 API 大多兼容 OpenAI 协议。** 本项目用 `langchain_openai.ChatOpenAI`，只要换 `base_url` + `api_key` + `model` 三件套，就能在阿里百炼 / SiliconFlow / DeepSeek 之间随意切换，代码零改动。

---

## 3. 目录结构与分层架构

```
smart_diancan/
├── api/
│   └── main.py              # 接口层：FastAPI 路由 + Pydantic 请求/响应模型
├── service/
│   └── diancan_service.py   # 服务层：对上层屏蔽工具细节的薄封装
├── agent/
│   ├── assistant.py         # 智能体：意图分析 → 选工具 → 执行（含重试与兜底）
│   └── mcp.py               # 三个 @tool 工具定义 + 提示词模板加载
├── tools/
│   ├── llm_tool.py          # 通用 LLM 调用（ChatOpenAI + ChatPromptTemplate + LCEL）
│   ├── pinecone_tool.py     # 向量库：嵌入/入库/相似检索（RAG 核心）
│   ├── db_tool.py           # MySQL：菜品查询（含上下文管理器封装）
│   ├── amap_tool.py         # 高德地图：地理编码、路径规划、配送判断
│   └── test*.py             # 练习用的测试脚本
├── prompt/
│   ├── general_inquiry.txt  # 常规咨询角色提示词（含餐厅"知识库"信息）
│   └── menu_inquiry.txt     # 菜品顾问角色提示词
├── ui/                      # Vue 3 前端（独立 npm 工程）
│   ├── src/App.vue          # 单页应用：聊天框 + 配送查询 + 菜品卡片
│   ├── src/api/index.js     # Axios 封装：baseURL='/api'，靠 Vite 代理转发
│   └── vite.config.js       # 端口 3000 + /api → 127.0.0.1:8000 代理
├── run.py                   # 后端启动脚本（uvicorn api.main:app）
├── requirements.txt         # Python 依赖
├── .env                     # 私密配置（密钥/密码）—— 绝不入库
└── docs/                    # 文档（本指南）
```

### 分层思想

```mermaid
flowchart TB
    U["浏览器 Vue3 (:3000)"] -->|"POST /api/chat"| V["Vite 代理<br/>剥掉 /api 前缀"]
    V -->|"POST /chat"| L1["接口层 api/main.py<br/>只管协议：参数校验(Pydantic)、状态码、响应格式"]
    L1 --> L2["服务层 service/<br/>只管编排：决定调用哪个业务函数"]
    L2 --> L3["智能体 agent/<br/>只管决策：LLM 分析意图 → 选工具 → 执行"]
    L3 --> L4["工具层 tools/<br/>只管落地：DB / 向量库 / 地图 / LLM 的真正读写"]
```

**为什么分层？** 每一层只依赖下一层的函数签名。例如换掉 MySQL 为 PostgreSQL，只需改 `db_tool.py`，接口层/前端完全无感。这是所有后端项目的通用骨架。

---

## 4. 请求全链路：一次对话是怎么流转的

以用户在聊天框输入 **"请给我推荐素食系列的菜品"** 为例：

```mermaid
sequenceDiagram
    autonumber
    actor U as 用户
    participant F as App.vue
    participant B as FastAPI (main.py)
    participant A as Agent (assistant.py)
    participant P as Pinecone
    participant L as LLM
    U->>F: 输入「推荐素食」
    F->>B: POST /api/chat {"query":...}
    Note over B: Vite 代理已剥掉 /api 前缀<br/>ChatRequest 校验通过
    B->>A: smart_chat(query)
    A->>A: analyse_intent_with_retry()
    A->>L: ① 意图分析(第1次LLM调用)
    L-->>A: {"tool_name":"menu_inquiry",<br/>"format_query":"推荐素食"}
    A->>P: ② search_menu_items_with_ids<br/>问题向量 → cosine检索 top2
    P-->>A: {contents:[菜品文本], ids:[...]}
    A->>L: ③ 检索结果拼入提示词生成回答<br/>(第2次LLM调用)
    L-->>A: 推荐文案
    A-->>B: {"recommendation":"...","menu_ids":["5"]}
    B->>B: isinstance(result, dict) →<br/>封装为 ChatResponse
    B-->>F: JSON
    F-->>U: 展示推荐文案<br/>menu_ids 高亮菜品卡片
```

**一次对话 = 两次 LLM 调用**：第一次决定"用什么工具"（路由），第二次生成"最终回答"。这是所有 Agent 系统的基本形态，区别只在路由的实现方式（本项目是提示词让 LLM 吐 JSON，LangChain 的 `create_tool_calling_agent` 则由模型原生的 function calling 完成）。

### 意图分析的三层容错设计（assistant.py 值得精读）

```mermaid
flowchart TD
    A["analyse_intent_with_retry(query)"] --> B["调用 LLM 输出 JSON 字符串"]
    B --> C{"_clean_json_response 清洗后<br/>json.loads + 字段/工具名校验通过?"}
    C -->|"成功"| D["返回 tool_name + format_query"]
    C -->|"失败"| E["记录错误信息<br/>拼入下一次提示词<br/>(让模型看着报错改错)"]
    E --> F{"已重试 3 次?"}
    F -->|"否 · sleep(1s)"| B
    F -->|"是"| G["关键词兜底 _fallback_intent_analysis<br/>含'配送/地址' → 配送工具<br/>含'推荐/菜品' → 菜品工具<br/>否则 → 常规咨询"]
    G --> H["返回工具选择(不依赖LLM, 保证系统可用)"]
```

> **学习要点**：LLM 输出是不可靠输入。生产系统必须假设"模型会吐出坏 JSON"，重试时把错误信息喂回去（self-healing），并永远准备一个不依赖 LLM 的兜底路径。

---

## 5. 工具层详解 tools/

### 5.1 llm_tool.py —— 12 行的通用 LLM 封装

```python
llm = ChatOpenAI(model_name=..., openai_api_key=..., openai_api_base=...)
chain = chat_prompt_template | llm        # LCEL：用 | 把组件串成链
response = chain.invoke({...})
return response.content
```

- **LCEL（LangChain Expression Language）**：`a | b` 产生一个 Runnable，`invoke()` 时数据从左往右流。提示词模板的 `{变量}` 由 `invoke` 的字典填充。
- `ChatPromptTemplate.from_messages([("system",...), ("human",...)])` 是标准的双角色结构：system 定人设，human 放用户输入。
- 换模型厂商只改 `.env` 三个值（见第 10 节）。

### 5.2 db_tool.py —— 用"上下文管理器"封装数据库连接

```python
class DataBaseConnection:
    def __enter__(self):     # with 进入时自动建连
        ...
    def __exit__(self, exc_type, exc_val, exc_tb):   # 退出时自动释放
        ...

with DataBaseConnection() as db:
    db.cursor.execute(query_sql)
    menu_items = db.cursor.fetchall()
```

- `__enter__/__exit__` 就是 `with` 语法的本质——**无论正常退出还是抛异常都保证关闭连接**，等价于 Java 的 try-with-resources。
- `cursor(dictionary=True)`：让查询结果直接返回 `{"列名": 值}` 字典而非元组，可读性大增。
- `mysql.connector.connect(..., charset="utf8")`：中文场景必须显式指定字符集。

**SQL 设计点**：`WHERE is_available = 1` —— 软删除标记。"下架"菜品不物理删除，只改标记，历史订单仍可追溯。

### 5.3 amap_tool.py —— 第三方 API 的健壮性封装

三个函数构成一条配送链：

```mermaid
flowchart TD
    A["check_delivery_range(地址, 模式)"] --> B["geocode_address(地址)<br/>GET /v3/geocode/geo"]
    B --> C{"status == 1 ?"}
    C -->|"否"| E["return status=fail + message"]
    C -->|"是"| F["得到用户地址经纬度"]
    F --> G["calculate_distance(餐厅坐标, 用户坐标, 模式)<br/>walking / electrobike / driving"]
    G --> H{"status == 1 ?"}
    H -->|"否"| E
    H -->|"是"| I{"distance(米) ≤ DELIVERY_RADIUS(米) ?"}
    I -->|"是"| J["in_range = True"]
    I -->|"否"| K["in_range = False"]
    J --> L["返回 distance(km) / duration /<br/>formatted_address / message"]
    K --> L
    L2["每次外呼都经过 safe_request:<br/>Retry(total=3, backoff=1) 失败 1s/2s/4s 退避<br/>SSL错误自动降级 HTTP 重试"] -.-> B
    L2 -.-> G
```

值得学习的三个工程细节：

1. **带重试的 Session**（`create_session_with_retries`）：`urllib3.Retry(total=3, backoff_factor=1)` → 失败后 1s/2s/4s 指数退避重试，应对高德接口偶发抖动。
2. **SSL 降级**（`safe_request`）：HTTPS 失败自动降级 HTTP 重试——解决老环境证书链过期问题。
3. **Literal 类型别名**：

```python
PathInputModel = Literal["1", "2", "3"]     # 外部协议：1步行 2骑行 3驾车
PathModel      = Literal["walking", "electrobike", "driving"]  # 内部协议：URL片段
PathModeConverter.to_mode()  # 显式映射转换，非法值直接 raise
```

   外部传参用简单编号，内部拼 URL 用英文单词，中间一个 Converter 类做隔离——**协议转换宁可显式写映射表，不要靠 if-else 散落各处**。

### 5.4 pinecone_tool.py —— RAG 核心见第 7 节

---

## 6. Agent 层详解 agent/ —— 手写智能体

### 6.1 @tool 装饰器（mcp.py）

```python
@tool
def menu_inquiry(query: str) -> Dict[str, Any]:
    """智能菜品咨询工具...（docstring）"""
```

- `@tool` 把普通函数包装成 LangChain `Tool` 对象，**函数名、类型注解、docstring 会被自动抽取成工具的"说明书"**——如果用模型原生 function calling，这份说明书就是给模型看的。
- 虽然本项目用提示词路由（不依赖 docstring），但把 docstring 写清楚依然是好习惯：它就是你给 Agent 的"工具使用手册"。
- 出错时 `raise ToolException(...)`，让工具异常与普通异常区分开。

### 6.2 提示词模板外置（prompt/*.txt）

角色提示词不放代码里，放 txt 文件由 `load_template()` 读取。好处：**改人设不用改代码**，非程序员也能维护话术。`general_inquiry.txt` 里写死了营业时间/地址/优惠活动——这就是最朴素的"知识库"，而 `menu_inquiry.txt` 的知识则来自 RAG 动态注入。

### 6.3 三个工具的返回类型设计

| 工具 | 返回 | 前端消费方式 |
|---|---|---|
| `general_inquiry` | `str` | `response.response` |
| `delivery_check_tool` | `str`（格式化配送信息） | `response.response` |
| `menu_inquiry` | `{"recommendation": str, "menu_ids": list}` | `response.recommendation` + 高亮卡片 |

接口层用 `isinstance(result, dict)` 区分后封装成不同 JSON 字段——**接口返回结构要为前端消费而设计**，这也是为什么 `menu_ids` 要单独返回（前端要做"推荐菜品高亮"交互）。

---

## 7. RAG：向量检索菜品推荐

RAG（Retrieval-Augmented Generation）= 检索增强生成。解决的问题是：**菜品是私有的、会变的数据，不该写死在提示词里，也不该指望模型训练时见过它。**

### 7.1 离线入库流程（upsert_menu_data）

```mermaid
flowchart LR
    A["MySQL menu_items<br/>WHERE is_available = 1"] --> B["get_all_menu_items()<br/>每道菜格式化为一行文本"]
    B --> C["RecursiveCharacterTextSplitter<br/>chunk_size=100 · 按换行符切分<br/>→ 一行 = 一道菜 = 一个chunk"]
    C --> D["嵌入模型 BAAI/bge-m3<br/>文本 → 1024 维浮点向量"]
    D --> E["Pinecone upsert<br/>(唯一id, 向量, metadata{原文,行号,类型})"]
```

### 7.2 在线检索流程（search_similar_menu_item）

```mermaid
flowchart LR
    Q["用户问题<br/>「推荐素食」"] --> E["同一个嵌入模型 bge-m3<br/>问题 → 1024 维向量"]
    E --> F["Pinecone index.query<br/>cosine 相似度 · top_k=2"]
    F --> G["取回 metadata.content<br/>正则提取「菜品ID:数字」"]
    G --> H["拼入提示词<br/>→ LLM 生成推荐回答"]
```

### 7.3 精读要点

1. **入库和查询必须用同一个嵌入模型**。不同模型的向量空间不通用——换了模型必须全量重新入库，且 Pinecone 索引的 `dimension` 是建索引时固定的，模型维度变了索引必须重建（本项目 `initialize_connection` 里做了维度校验，不匹配自动删旧建新）。
2. **切分策略贴合数据形态**：菜品文本天然一行一条，`separators=["\n"]` + `chunk_size=100` 恰好"一行一块"。通用文本才需要递归多级分隔符。
3. **metadata 里存原文**：向量库里查回来的是 id 和分数，靠 metadata.content 才能拿回原文喂给 LLM；`menu_ids` 也靠正则 `r"菜品ID:(\d+)"` 从原文提取——所以入库时文本格式化越规范，下游越好用。
4. **`clear_index_vectors()` 先删后插**：菜品数据变了直接全量重建，避免增量更新的一致性问题（小数据量的务实选择）。

---

## 8. 服务层与接口层

### 8.1 接口层三要素（main.py）

```python
class ChatRequest(BaseModel):
    query: str                      # 必填，类型不对直接 422

class ChatResponse(BaseModel):
    recommendation: Optional[str] = None
    menu_ids: Optional[List[str]] = None
    response: Optional[str] = None

@app.post("/chat", response_model=ChatResponse)
async def chat_endpoint(request: ChatRequest):
```

1. **Pydantic 运行时校验**：`Literal["1","2","3"]` 这类约束写在模型上，非法请求在进业务逻辑前就被挡下（422 响应）。Python 的 typing 只是静态提示，Pydantic 才是运行时约束——两者互补。
2. **`response_model=`**：自动完成响应序列化 + 在 `/docs` 生成接口文档。
3. **异常也要按契约返回**：`except` 分支同样返回完整的 `ChatResponse`/`DeliveryResponse`，绝不让 Pydantic 校验错误漏到客户端（本项目早期版本曾在此踩坑，见第 12 节）。

### 8.2 接口清单

| 方法 | 路径 | 请求体 | 响应要点 |
|---|---|---|---|
| POST | `/chat` | `{"query": "..."}` | 菜品类: `recommendation`+`menu_ids`；其余: `response` |
| POST | `/delivery` | `{"address": "...", "travel_mode": "2"}` | `in_range`/`distance`/`duration`/`message` |
| GET | `/menu/list` | - | `success`/`menu_items`/`count`/`message` |
| GET | `/health`、`/healthy` | - | 健康检查 |

---

## 9. 前端 Vue 3

### 9.1 跨域是怎么解决的

浏览器直接访问 `:8000` 会有跨域限制，本项目**不在后端配 CORS，而是让 Vite 开发服务器做反向代理**：

```js
// vite.config.js
server: {
  port: 3000,
  proxy: {
    '/api': {
      target: 'http://127.0.0.1:8000',
      changeOrigin: true,
      rewrite: (path) => path.replace(/^\/api/, '')   // /api/chat → /chat
    }
  }
}
```

前端永远请求同源的 `/api/*`，代理转发是服务器对服务器，不经过浏览器同源策略。**这是开发期最省事的跨域方案**；生产环境则由 Nginx 承担同样角色。

```mermaid
sequenceDiagram
    actor U as 浏览器(同源 :3000)
    participant V as Vite Dev Server
    participant S as FastAPI 后端(:8000)
    U->>V: GET /api/menu/list<br/>(同源请求, 不触发 CORS 检查)
    Note over V: 反向代理: 服务器对服务器转发<br/>URL 重写 /api/menu/list → /menu/list
    V->>S: GET /menu/list
    S-->>V: JSON
    V-->>U: JSON(响应仍来自同源, 浏览器直接放行)
```

### 9.2 Axios 统一封装（src/api/index.js)

- `baseURL: '/api'` + 请求/响应拦截器统一打日志、统一把 HTTP 错误翻译成用户能懂的话（404→"资源不存在"，500→"稍后再试"）。
- API 按业务分组导出：`chatAPI / deliveryAPI / menuAPI / healthAPI`，组件里 `chatAPI.sendMessage(query)` 一行调用。

### 9.3 响应的自适应渲染（App.vue）

```js
if (response.recommendation) {  → 展示推荐 + highlightRecommendedItems(menu_ids) }
else if (response.response)   {  → 展示普通回答 }
else                          {  → "抱歉，我无法理解您的问题。" }
```

前端对后端返回做**渐进式兜底**，任何字段缺失都有出路。

---

## 10. 环境配置 .env

`.env` 存放所有密钥，**必须加入 .gitignore，绝不提交仓库**。项目提供 `.env.example` 模板（无真实值），克隆后复制改名填值。

```ini
# ===== 高德地图 =====
AMAP_API_KEY=你的key
MERCHANT_LONGITUDE=116.365533        # 餐厅经度（配送起点）
MERCHANT_LATITUDE=40.102488          # 餐厅纬度
DELIVERY_RADIUS=2500                 # 配送半径（米）
DEFAULT_PATH_MODE=2                  # 默认 1步行 2骑行 3驾车

# ===== LLM（OpenAI兼容协议，三件套换厂商）=====
DASHSCOPE_API_KEY=sk-xxx
DASHSCOPE_API_BASE=https://api.siliconflow.cn/v1   # 注意带 /v1
DASHSCOPE_MODEL_NAME=Qwen/Qwen2.5-7B-Instruct      # 对话模型

# ===== 嵌入模型（RAG用，维度决定Pinecone索引dimension）=====
EMBEDDING_MODEL_NAME=BAAI/bge-m3                   # 1024维

# ===== Pinecone =====
PINECONE_API_KEY=pcsk_xxx
PINECONE_ENV=us-east-1

# ===== MySQL =====
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_USER_NAME=root
MYSQL_USER_PASSWORD=***
MYSQL_DB_NAME=menu
```

**代码里只允许 `os.getenv("KEY")` 读取，禁止把 key 写进源码作为默认值**——否则一提交 git 密钥就泄露（本项目曾犯，清理过程见第 12 节）。

对话模型与嵌入模型分开配置（`DASHSCOPE_MODEL_NAME` / `EMBEDDING_MODEL_NAME`）：两者是不同类型的模型，且嵌入模型换型号意味着维度变化、需要重建索引。

---

## 11. 启动与联调

### 首次准备

```bash
# 后端依赖
pip install -r requirements.txt

# 前端依赖
cd ui && npm install

# 数据库：创建 menu 库和 menu_items 表并导入菜品数据（见 db_tool.py 中的查询字段）
# 配置：复制 .env.example 为 .env，填入真实密钥

# RAG 灌数据（首次必须执行一次，否则检索为空）
python tools/pinecone_tool.py    # 打开 __main__ 中 upsert 那段
```

### 日常启动（顺序：先后端，再前端）

```bash
python run.py        # 终端1：后端 http://localhost:8000（/docs 可看接口文档）
cd ui && npm run dev # 终端2：前端 http://localhost:3000
```

### 冒烟自测路径

```bash
curl http://127.0.0.1:8000/health          # 后端活着
curl http://127.0.0.1:8000/menu/list       # 数据库通
# 向量检索通（中文body建议用Postman/Apifox发，避免终端编码问题）
```

---

## 12. 踩坑实录（重点阅读）

以下是本项目真实发生过的 8 个坑，每一个都是高频面试题级别的知识点。

### 坑1：`ModuleNotFoundError: No module named 'smart_diancan'`

**现象**：`python api/main.py` 直接崩。
**原因**：项目根目录本身就叫 `smart_diancan`，包是 `tools/service/api`，不存在 `smart_diancan` 这个包。`from smart_diancan.tools...` 永远找不到。
**教训**：import 路径必须与目录结构一致；入口要统一（本项目入口是根目录 `run.py`，它以 `uvicorn.run("api.main:app")` 启动，工作目录=根目录，所以 `from tools...` 成立）。

### 坑2：`.env` 用分号 `;` 注释 → 几十条 parse 警告

**现象**：启动时刷屏 `python-dotenv could not parse statement`。
**原因**：python-dotenv **只认 `#` 注释**，`;` 开头的行被当成坏语句跳过。
**教训**：配置文件格式以解析器的规则为准，不是以"看起来像注释"为准。

### 坑3：DashScope SDK 配 SiliconFlow 的 key → 401 InvalidApiKey

**现象**：嵌入请求 401。
**原因**：`dashscope.TextEmbedding.call()` 是**阿里私有协议 SDK，固定请求阿里域名**；`.env` 里改 `DASHSCOPE_API_BASE` 对它无效。SiliconFlow 走的是 OpenAI 兼容协议。
**教训**：**先分清服务端的协议，再选客户端**。OpenAI 兼容生态（`ChatOpenAI`/`OpenAIEmbeddings`）是最大公约数。
**修复**：`_embedding_content` 改用 `OpenAIEmbeddings(model, openai_api_key, openai_api_base)`。

### 坑4：base_url 少了 `/v1` → 404

OpenAI 客户端在 base_url 后拼 `/embeddings`、`/chat/completions`，官方地址是 `https://api.xxx.cn/v1/...`。**base_url 必须包含 `/v1`**。代码里做了自动补全的规范化，但根因要理解。

### 坑5：嵌入模型维度与索引维度不匹配

**现象**：`向量值不存在或者维度不匹配`。
**原因**：索引按旧模型 1536 维创建，新嵌入模型 bge-m3 输出 1024 维。Pinecone 的 dimension 建索引后不可改。
**教训**：**嵌入模型与向量索引是强绑定的**，换模型 = 重建索引 + 全量重灌。代码里加了启动时维度校验。

### 坑6：pytest 只跑 `test_*` 函数，`__main__` 不执行

**现象**：PyCharm 绿箭头跑 `db_tool.py`，只看到 `{'1': 1}`，没有菜品输出。
**原因**：函数名 `test_connection` 以 `test_` 开头 → PyCharm 自动用 pytest 运行器。pytest 通过 **import** 加载模块（`__name__ == "db_tool"` 而非 `"__main__"`），所以 `if __name__ == "__main__"` 块被跳过。
**教训**：`{'1': 1}` 就是 `SELECT 1` 的结果（字典游标），只证明连通性。想跑演示代码，用普通 Python 配置运行。

### 坑7：`node_modules` 拷贝损坏

**现象**：`npm run dev` 报 `ERR_MODULE_NOT_FOUND: vite/dist/node/cli.js`。
**原因**：直接复制项目导致二进制/链接文件不完整；且 node_modules 本就不该入 git 或拷贝。
**教训**：**node_modules 永远靠 `npm install` 重建**（package.json + package-lock.json 才是源），出现玄学报错先 `rm -rf node_modules && npm install`。

### 坑8：接口 404 —— 注释写了 `POST /chat` 但没实现

**现象**：前端聊天全部 404。
**原因**：模块 docstring 声明了三个接口，实际只写了两个；前端照着文档调，后端没有该路由。
**教训**：**文档/注释与代码不同步比没文档更糟**；FastAPI 自带 `/docs` 就是为了让文档永远从代码生成。

### 坑9（附加）：异常分支返回不完整 → pydantic 校验崩溃

`/delivery` 的 `except` 分支只填了 2 个字段，`DeliveryResponse` 有 8 个必填字段——一旦走到异常处理，处理程序自己先抛 ValidationError。**错误处理路径也是代码路径，要按同样的契约写**。

### 坑10（附加）：密钥硬编码在源码里

`os.getenv("PINECONE_API_KEY", "pcsk_真实key")` —— getenv 的第二个参数是"读不到时的默认值"，把真实 key 写这里，一提交 git 全世界都能看到。**清理原则：密钥的默认值只能是 None/空串，读不到就快速失败**。已提交的历史若含密钥，光删文件没用，要当作"已泄露"处理（换 key）。

---

## 13. 进阶练习建议

按难度递增，每条都能在现有代码上直接改：

1. **会话记忆**：当前每次对话独立无上下文。给 `/chat` 加 `conversation_id`，用内存字典或 Redis 存最近 N 轮，把历史拼进提示词。
2. **流式输出**：`/chat` 改为 SSE（`StreamingResponse`），前端 `EventSource`/fetch 流式渲染，体验立上一档次。
3. **真·LangChain Agent**：把手写的意图路由换成 `create_tool_calling_agent` + `AgentExecutor`，对比两者在模糊意图（"帮我看看南山区的能不能送"）上的表现。
4. **结构化输出**：`recommendation` 里让 LLM 顺带返回结构化字段（推荐理由标签、辣度匹配度），用 Pydantic + `with_structured_output` 约束。
5. **评测**：准备 20 个问题-期望工具对，写脚本批量测意图路由准确率，改造前后各跑一遍——这就是最简单的 LLM 评测集。
6. **部署**：`docker-compose` 编排 MySQL + 后端 + Nginx(前端静态资源+反向代理)，把 Vite 代理的活交给 Nginx。
7. **安全加固**：接口加 API Key 中间件；`menu/list` 加缓存；Pinecone 入库改增量（按菜品 id upsert 而非全量重建）。

---

## 附：关键调用速查

```python
# LLM 对话
from tools.llm_tool import call_llm
call_llm(query="用户问题", system_instruction="角色提示词")

# 智能体对话（自动意图路由）
from agent.assistant import chat_with_assistant
chat_with_assistant("推荐素食")

# RAG 检索
from tools.pinecone_tool import search_menu_items_with_ids
search_menu_items_with_ids(query="推荐素食", top_k=2)
# → {"contents": [...], "ids": ["5", ...], "scores": [0.28, ...]}

# 配送判断
from tools.amap_tool import check_delivery_range
check_delivery_range("北京市海淀区清华大学", "2")   # 2=骑行
# → {"status":"success","in_range":True,"distance":12.3,...}

# 菜品列表
from tools.db_tool import get_menu_items
get_menu_items()   # → [{...菜品字段}]
```
