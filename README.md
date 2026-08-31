# 🍽️ AiMenu 智能点餐系统

基于大模型的智能点餐助手：用户用自然语言聊天即可完成**菜品推荐、常规咨询、配送范围查询**，配合菜品展示与配送检查的完整全栈应用。

> 💡 想系统学习这个项目的实现原理？请阅读 **[综合学习指南](docs/LEARNING_GUIDE.md)** —— 含架构分层详解、RAG 原理、Agent 意图路由设计，以及 12 条真实踩坑实录。

## 📚 文档导航

| 文档 | 读者 | 内容 |
|---|---|---|
| [产品文档](docs/PRODUCT_DOC.md) | 产品/运营/想了解系统做什么 | 用户旅程、功能需求、业务规则、Roadmap |
| [开发文档](docs/DEVELOPMENT_DOC.md) | 接手开发的工程师 | 环境搭建、接口契约、模块 API、数据模型、部署 |
| [综合学习指南](docs/LEARNING_GUIDE.md) | 学习者 | 架构原理逐模块精读 + 12 条踩坑实录 |

## ✨ 核心功能

| 功能 | 说明 |
|---|---|
| 💬 智能对话 | 手写 Agent 自动分析意图并路由到三个工具：菜品推荐（RAG 语义检索）、常规咨询、配送查询 |
| 🍜 菜品展示 | MySQL 菜品列表，前端卡片式展示（价格/辣度/素食/过敏原标签） |
| 🚴 配送查询 | 高德地图地理编码 + 路径规划，判断地址是否在配送半径内，支持步行/骑行/驾车 |
| 🔍 语义检索 | Pinecone 向量库 + bge-m3 嵌入模型，菜品信息向量化后按语义匹配 |

## 🏗️ 架构一览

```mermaid
flowchart TB
    U["🖥️ 浏览器<br/>Vue 3 + Element Plus (:3000)"]
    V["⚡ Vite 代理<br/>/api/* → :8000，剥掉 /api 前缀"]
    subgraph BE["FastAPI 后端 (:8000)"]
        API["接口层 api/main.py<br/>Pydantic 校验 / 响应封装"]
        SVC["服务层 service/"]
        AG["智能体 agent/assistant.py<br/>意图分析 → 选工具 → 执行"]
    end
    subgraph TOOLS["工具层 tools/"]
        LLM["llm_tool<br/>通用 LLM 调用"]
        RAG["pinecone_tool<br/>向量检索 (RAG)"]
        DB["db_tool<br/>MySQL 菜品查询"]
        MAP["amap_tool<br/>高德地图"]
    end
    subgraph EXT["外部服务"]
        LLM2["对话 LLM<br/>Qwen2.5-7B"]
        PC["Pinecone"]
        MY["MySQL menu 库"]
        GA["高德开放平台"]
    end
    U --> V --> API --> SVC --> AG
    AG -->|"菜品推荐"| RAG
    AG -->|"生成回答"| LLM
    AG -->|"配送查询"| MAP
    SVC --> DB
    LLM --> LLM2
    RAG --> PC
    DB --> MY
    MAP --> GA
```

一次菜品推荐 = **两次 LLM 调用**：第一次路由意图，第二次基于检索到的菜品上下文生成回答。完整时序如下：

```mermaid
sequenceDiagram
    autonumber
    actor U as 用户
    participant F as Vue 前端
    participant B as FastAPI
    participant A as Agent
    participant P as Pinecone
    participant L as LLM
    U->>F: 输入「推荐素食」
    F->>B: POST /api/chat
    B->>A: smart_chat(query)
    A->>L: ① 意图分析
    L-->>A: {"tool_name":"menu_inquiry"}
    A->>P: ② 语义检索 top_k=2
    P-->>A: 菜品文本 + menu_ids
    A->>L: ③ 基于检索结果生成回答
    L-->>A: 推荐文案
    A-->>B: {"recommendation":"...","menu_ids":["5"]}
    B-->>F: JSON 响应
    F-->>U: 展示推荐 + 高亮菜品卡片
```

## 🛠️ 技术栈

| 分类 | 技术 |
|---|---|
| Web 框架 | FastAPI + Uvicorn |
| 数据校验 | Pydantic v2 |
| 大模型框架 | LangChain（@tool / ChatPromptTemplate / LCEL） |
| LLM 接入 | OpenAI 兼容协议（SiliconFlow / DashScope / DeepSeek 可切换） |
| 向量数据库 | Pinecone（Serverless + cosine） |
| 嵌入模型 | BAAI/bge-m3（1024 维） |
| 关系数据库 | MySQL |
| 地图服务 | 高德 Web 服务 API |
| 前端 | Vue 3 + Element Plus + Axios + Vite |

## 🚀 快速开始

### 1. 环境要求

- Python 3.10+、Node.js 16+
- MySQL 8.x（需创建 `menu` 库与 `menu_items` 表）
- 高德开放平台 key、SiliconFlow（或其他 OpenAI 兼容厂商）key、Pinecone key

### 2. 安装依赖

```bash
# 后端
pip install -r requirements.txt

# 前端
cd ui && npm install
```

### 3. 配置环境变量

```bash
# 复制模板（.env 含真实密钥已被 gitignore，不会提交）
cp .env.example .env
# 编辑 .env，填入你的 key 和数据库密码
```

### 4. 初始化向量库（首次必须）

菜品数据需要向量化灌入 Pinecone，否则语义检索为空：

```python
# 打开 tools/pinecone_tool.py，取消注释后运行：
# pinecone_db.upsert_menu_data(menu_data=None, batch_size=10)
python tools/pinecone_tool.py
```

### 5. 启动（顺序：先后端 → 再前端）

```bash
# 终端1：后端  http://localhost:8000 （接口文档 /docs）
python run.py

# 终端2：前端  http://localhost:3000
cd ui && npm run dev
```

浏览器打开 **http://localhost:3000** 即可使用。

## 📡 API 接口

| 方法 | 路径 | 请求体 | 说明 |
|---|---|---|---|
| POST | `/chat` | `{"query": "推荐素食"}` | 智能对话。菜品类返回 `recommendation` + `menu_ids`，其余返回 `response` |
| POST | `/delivery` | `{"address": "清华大学", "travel_mode": "2"}` | 配送范围查询（1步行 2骑行 3驾车） |
| GET | `/menu/list` | - | 菜品列表 |
| GET | `/health` | - | 健康检查 |

后端运行时访问 `http://localhost:8000/docs` 查看自动生成的交互式接口文档。

## 📁 目录结构

```
smart_diancan/
├── api/            # 接口层：FastAPI 路由 + Pydantic 模型
├── service/        # 服务层：业务编排
├── agent/          # 智能体：意图分析、工具定义(@tool)、提示词加载
├── tools/          # 工具层：LLM / 向量库 / MySQL / 高德地图
├── prompt/         # 角色提示词模板（txt 外置，改话术不改代码）
├── ui/             # Vue 3 前端（独立 npm 工程）
├── docs/           # 项目文档
├── run.py          # 后端启动入口
├── requirements.txt
├── .env.example    # 环境变量模板（复制为 .env 使用）
└── .gitignore      # 已排除 .env / node_modules 等敏感与生成文件
```

## ⚠️ 安全说明

- 所有密钥（LLM/高德/Pinecone/MySQL）均通过 `.env` 环境变量注入，**源码中无任何硬编码凭据**
- `.env` 已被 `.gitignore` 排除，请勿以任何形式提交到仓库
- 若密钥曾泄露到公开场所，请前往对应平台重置
