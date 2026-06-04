# RAG 知识库系统

基于检索增强生成 (RAG) 的本地知识库系统，支持文件上传、向量检索、语义重排序和 LLM 问答。

## 技术栈

- **后端**: Flask / Django（双实现，共享同一 API）
- **前端**: Vue 3 + Vite
- **向量检索**: FAISS (IndexFlatL2)
- **Embedding**: Ollama (`qwen3-embedding:0.6b`)
- **重排序**: `sentence-transformers` Cross-Encoder (`BAAI/bge-reranker-v2-m3`)
- **LLM**: DeepSeek API（兼容 OpenAI 接口）

## 一键启动

```bash
# bash / Git Bash
./start.sh

# Windows 命令提示符（双击 start.bat）
# Windows PowerShell（右键运行 start.ps1）
```

后端运行在 `http://localhost:9000`，前端运行在 `http://localhost:3000`。

## 手动安装

### 配置

复制 `.env.example` 为 `.env`，填入你的 API Key：

```bash
cp .env.example .env
```

### 后端

```bash
cd backend
pip install -r requirements.txt
PORT=9000 python main.py
```

### 前端

```bash
cd frontend
npm install
npm run dev
```

## API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/rag/upload/` | 上传文件，返回分块预览 |
| POST | `/api/rag/save/` | 保存选中分块到向量库 |
| GET  | `/api/rag/status/` | 知识库状态 |
| POST | `/api/rag/delete/` | 删除文档 |
| POST | `/api/rag/chat/` | RAG 问答 |
| GET  | `/api/rag/history/` | 聊天记录 |
| POST | `/api/rag/clear/` | 清空聊天记录 |

## RAG 流程

1. **上传** — 从 TXT/MD/PDF 提取文本，按策略分块（固定/递归，可配置 chunk_size 和 overlap）
2. **存储** — 通过 Ollama 生成 Embedding，存入 FAISS 索引
3. **查询** — 问题向量化 → FAISS 检索 Top-10 → 可选 Cross-Encoder 重排序 → 送入 LLM 生成回答

## 环境变量

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `OLLAMA_BASE_URL` | Ollama 服务地址 | `http://localhost:11434` |
| `EMBEDDING_MODEL` | Embedding 模型 | `qwen3-embedding:0.6b` |
| `RERANK_MODEL` | 重排序模型（设空禁用） | `BAAI/bge-reranker-v2-m3` |
| `LLM_API_KEY` | LLM API 密钥 | — |
| `LLM_BASE_URL` | LLM API 地址 | — |
| `LLM_MODEL` | LLM 模型名 | — |
