# 📈 A股自动化交易系统

> 基于 Python 的 A 股 ETF 量化交易系统，支持多策略信号生成、风险管理和定时调度。

![Python](https://img.shields.io/badge/Python-3.10+-blue?logo=python)
![License](https://img.shields.io/badge/License-MIT-green)
![Status](https://img.shields.io/badge/Status-Active-brightgreen)

---

## ✨ 功能特性

- **多策略信号引擎** — 箱体震荡 / 趋势突破 / 事件驱动，三种策略可选
- **技术指标组合** — RSI + 布林带 + MACD + 成交量，多维度信号确认
- **智能仓位管理** — 半凯利公式动态计算仓位，兼顾收益与风险
- **完善风控体系** — 单笔止损、移动止盈、总仓位限制、回撤停机
- **定时自动调度** — 盘前扫描 → 盘中每 15 分钟 → 收盘复盘，全自动运行
- **模块化设计** — 数据获取、策略、风控、调度各模块独立，易于扩展

---

## 🏗️ 项目结构

```
├── 总规划.md              # 90天量化学习路线图
├── quantwiki.png          # 量化知识图谱
├── python/                # Python 练习脚本
└── 量化/
    └── auto-trading/      # 核心交易系统
        ├── config/
        │   └── settings.yaml      # 全局配置（标的、仓位、风控参数）
        ├── src/
        │   ├── main.py            # 主入口（CLI 参数解析）
        │   ├── data_fetcher.py    # 数据获取（akshare 接口）
        │   ├── strategy.py        # 策略引擎（信号生成）
        │   ├── indicators.py      # 技术指标计算
        │   ├── risk_manager.py    # 风险管理（凯利公式 + 仓位控制）
        │   ├── notifier.py        # 信号推送
        │   └── scheduler.py       # 定时调度
        ├── logs/                  # 运行日志（自动生成）
        ├── data/                  # 数据缓存（自动生成）
        ├── requirements.txt       # Python 依赖
        └── run.sh                 # 一键启动脚本
```

---

## 🚀 快速开始

### 1. 安装依赖

```bash
cd 量化/auto-trading

# 创建虚拟环境
python -m venv venv
source venv/bin/activate

# 安装依赖
pip install -r requirements.txt
```

### 2. 运行系统

```bash
# 方式一：使用启动脚本（推荐，自动管理虚拟环境）
./run.sh once       # 立即执行一次扫描
./run.sh intra      # 盘中自动扫描（交易时间每 15 分钟）
./run.sh daily      # 收盘后复盘
./run.sh backtest   # 策略回测（默认 60 日）

# 方式二：直接运行
python src/main.py --mode once
python src/main.py --mode intra
python src/main.py --mode daily
python src/main.py --mode backtest --backtest-days 60
```

---

## 📊 策略说明

### 交易标的

| 代码 | 名称 | 策略 |
|------|------|------|
| 512480 | 半导体ETF | 箱体 + 趋势混合 |
| 588000 | 科创50ETF | 箱体 + 趋势混合 |
| 512880 | 证券ETF | 纯箱体策略 |
| 512660 | 军工ETF | 事件驱动 + 箱体 |
| 512010 | 医药ETF | 纯箱体策略 |
| 515790 | 光伏ETF | 箱体 + 趋势混合 |
| 515030 | 新能源车ETF | 箱体 + 趋势混合 |

### 风控参数

| 参数 | 值 | 说明 |
|------|-----|------|
| 初始资金 | 100万 | 模拟盘 |
| 最大总仓位 | 80% | 保留 20% 现金 |
| 单只最大仓位 | 30% | 分散风险 |
| 单笔止损 | -5% | 硬止损 |
| 箱体止盈 | +8% | 箱体策略目标 |
| 趋势止盈 | +15% | 趋势策略目标 |
| 回撤警告 | 20% | 触发警告 |
| 回撤停机 | 30% | 停止交易 |
| 凯利系数 | 0.5 | 半凯利，保守配置 |

---

## 🛠️ 技术栈

| 类别 | 工具 |
|------|------|
| 数据获取 | [akshare](https://github.com/akfamily/akshare) |
| 数据处理 | pandas, numpy |
| 技术指标 | scipy, 自研 indicators |
| 可视化 | matplotlib, mplfinance |
| 调度 | schedule |
| 配置 | pyyaml |

---

## 📝 配置说明

所有参数集中在 `config/settings.yaml`，可自由调整：

- `account` — 资金与仓位限制
- `risk` — 止损止盈、回撤控制
- `scan` — 扫描间隔、自选股列表
- `indicators` — 技术指标参数
- `schedule` — 交易时间、调度计划
- `logging` — 日志级别与文件设置

---

## 📅 学习路线

本项目是 90 天量化学习计划的一部分：

1. **Phase 1** — Python 基础（2周）
2. **Phase 2** — 数据分析 pandas/numpy（3-4周）
3. **Phase 3** — 统计学与金融直觉（3-4周）
4. **Phase 4** — 量化项目实战（4-6周）← 当前阶段
5. **Phase 5** — 输出与求职准备

详见 [总规划.md](./总规划.md)

---

## ⚠️ 免责声明

本项目仅用于**学习研究**和**模拟交易**，不构成任何投资建议。策略回测结果不代表未来收益，实盘交易需谨慎。

---

## 📄 License

MIT License
