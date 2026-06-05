# A股自动化交易系统 - 东方财富模拟赛

## 项目目标
100万资金，全自动化交易信号系统，追求高收益率排名。

## 策略概述
- **标的**：高波动行业ETF（半导体、科创50、证券、军工等）
- **策略**：RSI + 布林带 + 成交量 组合信号
- **仓位管理**：半凯利公式
- **风控**：单笔止损-5%，移动止盈，总仓位≤80%

## 自动化流程
1. 盘中：每15分钟扫描一次信号
2. 收盘后：复盘+生成次日计划
3. 信号推送：控制台输出 + 日志记录

## 目录结构
```
auto-trading/
├── config/
│   ├── settings.yaml        # 全局配置（标的、仓位参数等）
│   └── watchlist.yaml       # 自选股/ETF列表
├── src/
│   ├── data_fetcher.py      # 数据获取（akshare）
│   ├── strategy.py          # 策略引擎（信号生成）
│   ├── risk_manager.py      # 风险管理（凯利公式+仓位控制）
│   ├── portfolio.py         # 组合管理
│   ├── notifier.py          # 信号推送
│   ├── scheduler.py         # 定时调度
│   └── main.py              # 主入口
├── logs/                    # 日志文件
├── data/                    # 缓存数据
├── notebooks/               # Jupyter分析笔记
├── requirements.txt         # Python依赖
└── README.md
```

## 安装

### Arch Linux (pacman + yay)

**必须用虚拟环境**（Arch 的 PEP 668 机制禁止直接 pip install）：

```bash
# 1. 确保 Python >= 3.10
python --version

# 2. 安装系统级依赖
sudo pacman -S gcc gcc-fortran openblas lapack

# 3. 创建虚拟环境（在项目目录下）
cd ~/项目/量化/auto-trading
python -m venv venv

# 4. 激活虚拟环境
source venv/bin/activate

# 5. 安装依赖
pip install -r requirements.txt
```

> 以后每次运行前都要先激活虚拟环境：`source venv/bin/activate`
> 或者直接用 `./run.sh` 自动处理。

### 其他 Linux
```bash
pip install -r requirements.txt
```

## 运行
```bash
# 盘中自动扫描（交易时间内每15分钟运行）
python src/main.py --mode intra

# 收盘后复盘
python src/main.py --mode daily

# 一次性分析
python src/main.py --mode once
```
