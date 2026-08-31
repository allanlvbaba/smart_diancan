# 🍽️ AiMenu 智能点餐系统

基于大模型的智能点餐助手：用户用自然语言聊天即可完成**菜品推荐、常规咨询、配送范围查询**，配合菜品展示与配送检查的完整全栈应用。

> 💡 想系统学习这个项目的实现原理？请阅读 **[综合学习指南](docs/LEARNING_GUIDE.md)** —— 含架构分层详解、RAG 原理、Agent 意图路由设计，以及 12 条真实踩坑实录。

## ✨ 核心功能

| 功能 | 说明 |
|---|---|
| 💬 智能对话 | 手写 Agent 自动分析意图并路由到三个工具：菜品推荐（RAG 语义检索）、常规咨询、配送查询 |
| 🍜 菜品展示 | MySQL 菜品列表，前端卡片式展示（价格/辣度/素食/过敏原标签） |
| 🚴 配送查询 | 高德地图地理编码 + 路径规划，判断地址是否在配送半径内，支持步行/骑行/驾车 |
| 🔍 语义检索 | Pinecone 向量库 + bge-m3 嵌入模型，菜品信息向量化后按语义匹配 |

## 🏗️ 架构一览

```
浏览器 (Vue3 + Element Plus, :3000)
        │  /api/*
        ▼
Vite 代理（开发期跨域方案）
        ▼
FastAPI 接口层 (:8000)          api/main.py
        ▼
服务层                           service/diancan_service.py
        ▼
智能体 Agent                     agent/assistant.py
   ├─ LLM 意图分析（JSON路由 + 重试 + 关键词兜底）
   └─ 工具执行                   agent/mcp.py (@tool)
        ▼
工具层 tools/
   ├── llm_tool.py       通用 LLM 调用（OpenAI 兼容协议）
   ├── pinecone_tool.py  RAG：嵌入/入库/相似检索
   ├── db_tool.py        MySQL 菜品查询
   └── amap_tool.py      高德地图（地理编码/路径规划）
```

一次菜品推荐 = **两次 LLM 调用**：第一次路由意图，第二次基于检索到的菜品上下文生成回答。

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
