#!/bin/bash
# A股自动化交易系统 - 快速启动脚本（自动管理虚拟环境）

cd "$(dirname "$0")"

# 检查虚拟环境，不存在则自动创建
if [ ! -d "venv" ]; then
    echo "🔧 首次运行：创建 Python 虚拟环境..."
    python -m venv venv
    source venv/bin/activate
    echo "📦 安装依赖..."
    pip install -r requirements.txt
else
    source venv/bin/activate
fi

PYTHON="venv/bin/python"

case "$1" in
    once)
        echo "▶️  执行一次性扫描..."
        $PYTHON src/main.py --mode once
        ;;
    intra)
        echo "▶️  启动盘中自动扫描..."
        $PYTHON src/main.py --mode intra
        ;;
    daily)
        echo "▶️  执行收盘后复盘..."
        $PYTHON src/main.py --mode daily
        ;;
    backtest)
        echo "▶️  执行策略回测..."
        $PYTHON src/main.py --mode backtest --backtest-days 60
        ;;
    *)
        echo "用法: ./run.sh {once|intra|daily|backtest}"
        echo ""
        echo "  once     - 立即执行一次扫描"
        echo "  intra    - 盘中自动扫描（定时运行，交易时间每15分钟）"
        echo "  daily    - 收盘后复盘"
        echo "  backtest - 策略回测（默认60日）"
        exit 1
        ;;
esac
