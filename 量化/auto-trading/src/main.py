#!/usr/bin/env python3
"""
A股自动化交易系统 - 主入口
东方财富模拟赛专用

用法:
    python main.py --mode intra     # 盘中自动扫描（定时运行）
    python main.py --mode daily     # 收盘后复盘
    python main.py --mode once      # 立即执行一次扫描
    python main.py --mode backtest  # 回测模式
"""
import sys
import os
import argparse
import logging
import yaml
from datetime import datetime

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_fetcher import fetch_etf_daily, fetch_etf_realtime, fetch_market_overview
from strategy import StrategyEngine, Signal
from risk_manager import RiskManager
from notifier import Notifier
from scheduler import TradingScheduler


def setup_logging(config: dict):
    """配置日志"""
    log_cfg = config.get("logging", {})
    log_file = log_cfg.get("file", "logs/trading.log")
    os.makedirs(os.path.dirname(log_file), exist_ok=True)

    logging.basicConfig(
        level=getattr(logging, log_cfg.get("level", "INFO")),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )


def load_config() -> dict:
    """加载配置文件"""
    config_path = os.path.join(
        os.path.dirname(os.path.dirname(__file__)), "config", "settings.yaml"
    )
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


class TradingSystem:
    """交易系统核心"""

    def __init__(self, config: dict):
        self.config = config
        self.strategy_cfg = config.get("scan", {}).get("watchlist", [])

        self.engine = StrategyEngine(config)
        self.risk_mgr = RiskManager(config)
        self.notifier = Notifier()
        self.logger = logging.getLogger("TradingSystem")

    def scan_all(self):
        """扫描所有标的，生成信号"""
        self.notifier.print_header("🔍 全标的扫描")

        # 市场概况
        overview = fetch_market_overview()
        if overview:
            self.notifier.print_market_overview(overview)

        signals = []
        for item in self.strategy_cfg:
            code = item["code"]
            name = item["name"]
            strategy_type = item.get("strategy", "box_trend")

            try:
                # 获取数据
                df = fetch_etf_daily(code, days=120)
                if df.empty:
                    self.logger.warning(f"跳过 {code} {name}: 无数据")
                    continue

                # 策略分析
                signal = self.engine.analyze(code, name, df, strategy_type)
                signals.append(signal)

                # 风险管理：计算仓位
                current_price = df["close"].iloc[-1]
                position_result = self.risk_mgr.calculate_position(signal, current_price)

                # 打印信号
                self.notifier.print_signal(signal, position_result)

            except Exception as e:
                self.logger.error(f"分析 {code} {name} 失败: {e}")

        # 扫描摘要
        self.notifier.print_scan_summary(signals)

        # 组合概况
        summary = self.risk_mgr.get_portfolio_summary()
        self.notifier.print_portfolio(summary, self.risk_mgr.positions)

        return signals

    def check_positions(self):
        """检查现有持仓的止损止盈"""
        self.notifier.print_header("📋 持仓检查")

        if not self.risk_mgr.positions:
            print("  当前无持仓")
            return

        for symbol, pos in self.risk_mgr.positions.items():
            try:
                rt = fetch_etf_realtime(symbol)
                if not rt:
                    continue

                current_price = rt.get("price", 0)
                result = self.risk_mgr.check_stop_loss_take_profit(symbol, current_price)

                if result["action"] == "SELL":
                    self.notifier.print_signal(
                        type('Signal', (), {
                            'symbol': symbol, 'name': pos.get("name", ""),
                            'action': 'SELL', 'price': current_price,
                            'confidence': 1.0, 'reason': result["reason"],
                            'strategy': '风险管理', 'stop_loss': 0, 'take_profit': 0,
                        })(),
                        {"can_trade": True, "action": "SELL",
                         "quantity": pos["quantity"],
                         "amount": pos["quantity"] * current_price,
                         "reason": result["reason"]}
                    )
                else:
                    pnl_pct = (current_price - pos["cost"]) / pos["cost"]
                    print(f"  {symbol} {pos.get('name','')}: "
                          f"现价{current_price:.3f} 成本{pos['cost']:.3f} "
                          f"盈亏{pnl_pct:+.1%} | {result['reason']}")

            except Exception as e:
                self.logger.error(f"检查 {symbol} 持仓失败: {e}")

    def daily_review(self):
        """收盘后复盘"""
        self.notifier.print_header("📊 收盘后复盘")

        # 1. 检查持仓
        self.check_positions()

        # 2. 全标的扫描（为次日做准备）
        self.scan_all()

        # 3. 组合摘要
        summary = self.risk_mgr.get_portfolio_summary()
        self.notifier.print_portfolio(summary, self.risk_mgr.positions)

        # 4. 打印次日操作建议
        print(f"\n{'='*60}")
        print(f"  📋 次日操作建议")
        print(f"{'='*60}")
        print(f"  请根据以上信号，在东方财富模拟盘中手动下单")
        print(f"  建议优先处理置信度 > 60% 的买入信号")
        print(f"  持仓标的请关注止损止盈线")

    def backtest(self, days: int = 60):
        """
        回测模式：用历史数据验证策略
        """
        self.notifier.print_header(f"📈 策略回测（近{days}日）")

        total_trades = 0
        win_trades = 0
        total_pnl = 0

        for item in self.strategy_cfg:
            code = item["code"]
            name = item["name"]
            strategy_type = item.get("strategy", "box_trend")

            try:
                df = fetch_etf_daily(code, days=days + 60)
                if len(df) < 60:
                    continue

                # 逐日模拟
                trades = []
                position = None

                for i in range(60, len(df) - 1):
                    hist = df.iloc[:i + 1].copy()
                    signal = self.engine.analyze(code, name, hist, strategy_type)
                    next_day = df.iloc[i + 1]

                    if signal.action == Signal.BUY and position is None:
                        position = {
                            "buy_price": next_day["open"],
                            "buy_date": df.index[i + 1].strftime("%Y-%m-%d"),
                            "stop_loss": signal.stop_loss,
                            "take_profit": signal.take_profit,
                        }
                    elif signal.action == Signal.SELL and position is not None:
                        sell_price = next_day["open"]
                        pnl_pct = (sell_price - position["buy_price"]) / position["buy_price"]
                        trades.append({
                            "date": position["buy_date"],
                            "buy": position["buy_price"],
                            "sell": sell_price,
                            "pnl_pct": pnl_pct,
                        })
                        total_pnl += pnl_pct
                        if pnl_pct > 0:
                            win_trades += 1
                        total_trades += 1
                        position = None

                    # 检查止损止盈
                    if position:
                        if next_day["low"] <= position["stop_loss"]:
                            pnl_pct = (position["stop_loss"] - position["buy_price"]) / position["buy_price"]
                            trades.append({
                                "date": position["buy_date"],
                                "buy": position["buy_price"],
                                "sell": position["stop_loss"],
                                "pnl_pct": pnl_pct,
                            })
                            total_pnl += pnl_pct
                            total_trades += 1
                            position = None
                        elif next_day["high"] >= position["take_profit"]:
                            pnl_pct = (position["take_profit"] - position["buy_price"]) / position["buy_price"]
                            trades.append({
                                "date": position["buy_date"],
                                "buy": position["buy_price"],
                                "sell": position["take_profit"],
                                "pnl_pct": pnl_pct,
                            })
                            total_pnl += pnl_pct
                            if pnl_pct > 0:
                                win_trades += 1
                            total_trades += 1
                            position = None

                # 打印结果
                win_rate = win_trades / total_trades if total_trades > 0 else 0
                avg_pnl = total_pnl / total_trades if total_trades > 0 else 0
                print(f"\n  {code} {name}:")
                print(f"    交易次数: {total_trades}")
                print(f"    胜率:     {win_rate:.1%}")
                print(f"    平均盈亏: {avg_pnl:+.2%}")
                print(f"    累计盈亏: {total_pnl:+.2%}")

                if trades:
                    for t in trades[-5:]:  # 最近5笔
                        emoji = "✅" if t["pnl_pct"] > 0 else "❌"
                        print(f"      {emoji} {t['date']} 买{t['buy']:.3f} 卖{t['sell']:.3f} {t['pnl_pct']:+.1%}")

            except Exception as e:
                self.logger.error(f"回测 {code} {name} 失败: {e}")


def main():
    parser = argparse.ArgumentParser(description="A股自动化交易系统")
    parser.add_argument(
        "--mode", choices=["intra", "daily", "once", "backtest"],
        default="once", help="运行模式"
    )
    parser.add_argument("--backtest-days", type=int, default=60, help="回测天数")
    args = parser.parse_args()

    # 加载配置
    config = load_config()
    setup_logging(config)

    # 创建系统
    system = TradingSystem(config)

    if args.mode == "once":
        system.scan_all()
        system.check_positions()

    elif args.mode == "intra":
        scheduler = TradingScheduler(
            config,
            scan_func=lambda: (system.scan_all(), system.check_positions()),
            review_func=system.daily_review,
        )
        scheduler.run()

    elif args.mode == "daily":
        system.daily_review()

    elif args.mode == "backtest":
        system.backtest(days=args.backtest_days)


if __name__ == "__main__":
    main()
