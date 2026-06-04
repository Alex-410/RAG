#!/bin/bash
# RAG 系统一键启动脚本
# 后端端口: 9000，前端端口: 3000

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
BACKEND_DIR="$SCRIPT_DIR/backend"
FRONTEND_DIR="$SCRIPT_DIR/frontend"
PORT=9000

cleanup() {
    echo ""
    echo "正在关闭服务..."
    [ -n "$BACKEND_PID" ] && kill "$BACKEND_PID" 2>/dev/null
    [ -n "$FRONTEND_PID" ] && kill "$FRONTEND_PID" 2>/dev/null
    echo "已关闭"
    exit 0
}
trap cleanup SIGINT SIGTERM

echo "========================================="
echo "  RAG 知识库系统 — 一键启动"
echo "========================================="

# 1. 检查 Ollama
echo "[1/3] 检查 Ollama..."
if curl -s http://localhost:11434 > /dev/null 2>&1; then
    echo "  → Ollama 已在运行"
else
    echo "  → 启动 Ollama..."
    ollama serve &
    sleep 3
    if ! curl -s http://localhost:11434 > /dev/null 2>&1; then
        echo "  ⚠ Ollama 启动失败，请手动启动"
    else
        echo "  → Ollama 已启动"
    fi
fi

# 2. 启动后端 (Flask)
echo "[2/3] 启动后端 (端口 $PORT)..."
cd "$BACKEND_DIR"
PORT=$PORT python main.py &
BACKEND_PID=$!
cd "$SCRIPT_DIR"
sleep 2
echo "  → 后端 PID: $BACKEND_PID"

# 3. 启动前端
echo "[3/3] 启动前端 (端口 3000)..."
cd "$FRONTEND_DIR"
npm run dev &
FRONTEND_PID=$!
cd "$SCRIPT_DIR"

echo ""
echo "========================================="
echo "  启动完成！"
echo "  后端 API: http://localhost:$PORT"
echo "  前端界面: http://localhost:3000"
echo "  按 Ctrl+C 停止所有服务"
echo "========================================="

wait
