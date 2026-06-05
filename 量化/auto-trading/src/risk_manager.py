"""
风险管理模块 - 凯利公式 + 仓位控制 + 回撤管理
"""
import pandas as pd
import numpy as np
import logging
import json
import os
from datetime import datetime

logger = logging.getLogger(__name__)

TRADE_LOG = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs", "trades.json")


class TradeRecord:
    """单笔交易记录"""
    def __init__(self, symbol, name, action, price, quantity, date=None,
                 strategy="", stop_loss=0, take_profit=0):
        self.symbol = symbol
        self.name = name
        self.action = action          # BUY / SELL
        self.price = price
        self.quantity = quantity
        self.date = date or datetime.now().strftime("%Y-%m-%d %H:%M")
        self.strategy = strategy
        self.stop_loss = stop_loss
        self.take_profit = take_profit
        self.pnl = 0                  # 盈亏金额
        self.pnl_pct = 0              # 盈亏比例
        self.status = "OPEN"          # OPEN / CLOSED

    def to_dict(self):
        return self.__dict__


class RiskManager:
    """
    风险管理器
    - 凯利公式仓位计算
    - 单笔止损止盈
    - 总仓位控制
    - 回撤管理
    """

    def __init__(self, config: dict):
        self.config = config
        self.account_cfg = config.get("account", {})
        self.risk_cfg = config.get("risk", {})

        self.initial_capital = self.account_cfg.get("initial_capital", 1000000)
        self.current_capital = self.initial_capital
        self.peak_capital = self.initial_capital

        self.max_position_pct = self.account_cfg.get("max_position_pct", 0.80)
        self.min_cash_pct = self.account_cfg.get("min_cash_pct", 0.20)
        self.max_single_position = self.account_cfg.get("max_single_position", 0.30)
        self.max_holdings = self.account_cfg.get("max_holdings", 4)

        self.single_stop_loss = self.risk_cfg.get("single_stop_loss", -0.05)
        self.trailing_stop_trigger = self.risk_cfg.get("trailing_stop_trigger", 0.05)
        self.max_drawdown_warning = self.risk_cfg.get("max_drawdown_warning", 0.20)
        self.max_drawdown_halt = self.risk_cfg.get("max_drawdown_halt", 0.30)
        self.kelly_fraction = self.risk_cfg.get("kelly_fraction", 0.5)

        # 持仓记录
        self.positions = {}     # {symbol: {"quantity": int, "cost": float, "stop_loss": float, "take_profit": float}}
        self.trade_history = [] # [TradeRecord]

        # 交易统计（用于凯利公式）
        self.win_count = 0
        self.loss_count = 0
        self.total_pnl = 0
        self.avg_win = 0
        self.avg_loss = 0

        self._load_history()

    def _load_history(self):
        """加载历史交易记录"""
        os.makedirs(os.path.dirname(TRADE_LOG), exist_ok=True)
        if os.path.exists(TRADE_LOG):
            try:
                with open(TRADE_LOG, "r") as f:
                    data = json.load(f)
                    self.win_count = data.get("win_count", 0)
                    self.loss_count = data.get("loss_count", 0)
                    self.avg_win = data.get("avg_win", 0)
                    self.avg_loss = data.get("avg_loss", 0)
                    self.positions = data.get("positions", {})
                    logger.info(f"加载历史记录: 胜{self.win_count} 负{self.loss_count}")
            except Exception:
                pass

    def save_history(self):
        """保存交易记录"""
        os.makedirs(os.path.dirname(TRADE_LOG), exist_ok=True)
        data = {
            "win_count": self.win_count,
            "loss_count": self.loss_count,
            "avg_win": self.avg_win,
            "avg_loss": self.avg_loss,
            "positions": self.positions,
            "last_update": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
        with open(TRADE_LOG, "w") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def kelly_position_size(self, win_rate: float = None, avg_win_loss_ratio: float = None) -> float:
        """
        凯利公式计算最优仓位

        f* = (bp - q) / b
        - b = 盈亏比 (avg_win / |avg_loss|)
        - p = 胜率
        - q = 1 - p

        返回: 建议仓位比例 (0-1)，使用半凯利
        """
        total_trades = self.win_count + self.loss_count

        if total_trades < 10:
            # 数据不足，使用固定保守仓位
            logger.info(f"交易数据不足({total_trades}笔)，使用固定仓位15%")
            return 0.15

        if win_rate is None:
            win_rate = self.win_count / total_trades

        if avg_win_loss_ratio is None:
            if self.avg_loss != 0:
                avg_win_loss_ratio = self.avg_loss and abs(self.avg_win / self.avg_loss) or 1.5
            else:
                avg_win_loss_ratio = 1.5

        b = avg_win_loss_ratio
        p = win_rate
        q = 1 - p

        kelly = (b * p - q) / b

        if kelly <= 0:
            logger.warning(f"凯利值为负({kelly:.2%})，期望收益为负，建议空仓")
            return 0.0

        # 半凯利
        half_kelly = kelly * self.kelly_fraction

        # 限制在合理范围内
        position_size = min(half_kelly, self.max_single_position)
        position_size = max(position_size, 0.05)  # 最低5%

        logger.info(
            f"凯利公式: 胜率={p:.1%}, 盈亏比={b:.2f}, "
            f"凯利={kelly:.1%}, 半凯利={half_kelly:.1%}, 实际={position_size:.1%}"
        )
        return position_size

    def calculate_position(self, signal, current_price: float) -> dict:
        """
        根据信号和当前状态计算实际可操作的仓位

        Returns:
            dict: {
                "can_trade": bool,
                "action": "BUY" / "SELL" / "HOLD",
                "quantity": int (手数，1手=100份),
                "amount": float (金额),
                "reason": str,
                "stop_loss": float,
                "take_profit": float,
            }
        """
        symbol = signal.symbol
        result = {
            "can_trade": False,
            "action": "HOLD",
            "quantity": 0,
            "amount": 0,
            "reason": "",
            "stop_loss": 0,
            "take_profit": 0,
        }

        # 检查回撤限制
        drawdown = (self.peak_capital - self.current_capital) / self.peak_capital
        if drawdown >= self.max_drawdown_halt:
            result["reason"] = f"⚠️ 回撤达{drawdown:.1%}，超过停机线{self.max_drawdown_halt:.0%}，停止交易"
            logger.warning(result["reason"])
            return result

        action = signal.action if hasattr(signal, 'action') else signal.get('action', 'HOLD')
        if action == "BUY":
            return self._calc_buy_position(signal, current_price, result, drawdown)
        elif action == "SELL":
            return self._calc_sell_position(signal, current_price, result)

        result["reason"] = "信号为HOLD，不操作"
        return result

    def _calc_buy_position(self, signal, price, result, drawdown):
        """计算买入仓位"""
        symbol = signal.symbol

        # 检查是否已持有
        if symbol in self.positions:
            result["reason"] = f"已持有 {symbol}，不重复买入"
            return result

        # 检查持仓数量限制
        if len(self.positions) >= self.max_holdings:
            result["reason"] = f"持仓数已达上限({self.max_holdings})，不新增"
            return result

        # 检查总仓位
        total_invested = sum(
            pos["quantity"] * pos["cost"] for pos in self.positions.values()
        )
        current_position_pct = total_invested / self.current_capital

        if current_position_pct >= self.max_position_pct:
            result["reason"] = f"总仓位{current_position_pct:.1%}已达上限{self.max_position_pct:.0%}"
            return result

        # 凯利公式计算仓位
        kelly_pct = self.kelly_position_size()

        # 根据信号置信度调整
        confidence = getattr(signal, 'confidence', 0.5)
        adjusted_pct = kelly_pct * confidence

        # 回撤越大，仓位越轻
        if drawdown > self.max_drawdown_warning:
            adjusted_pct *= 0.5
            logger.info(f"回撤警告，仓位减半至{adjusted_pct:.1%}")

        # 计算买入金额和数量
        available_cash = self.current_capital * (1 - self.min_cash_pct)
        max_invest = self.current_capital * adjusted_pct
        amount = min(max_invest, available_cash)

        # ETF 1手 = 100份
        quantity = int(amount / price / 100) * 100
        actual_amount = quantity * price

        if quantity < 100 or actual_amount < 1000:
            result["reason"] = f"计算仓位过小({actual_amount:.0f}元/{quantity}份)，不操作"
            return result

        # 止损止盈
        stop_loss = signal.stop_loss if signal.stop_loss > 0 else price * (1 + self.single_stop_loss)
        take_profit = signal.take_profit if signal.take_profit > 0 else price * 1.08

        result.update({
            "can_trade": True,
            "action": "BUY",
            "quantity": quantity,
            "amount": actual_amount,
            "reason": f"凯利仓位{kelly_pct:.1%} × 置信度{confidence:.0%} = {adjusted_pct:.1%}",
            "stop_loss": round(stop_loss, 3),
            "take_profit": round(take_profit, 3),
        })
        return result

    def _calc_sell_position(self, signal, price, result):
        """计算卖出仓位"""
        symbol = signal.symbol

        if symbol not in self.positions:
            result["reason"] = f"未持有 {symbol}，无法卖出"
            return result

        pos = self.positions[symbol]
        quantity = pos["quantity"]

        result.update({
            "can_trade": True,
            "action": "SELL",
            "quantity": quantity,
            "amount": quantity * price,
            "reason": signal.reason if hasattr(signal, 'reason') else "策略卖出信号",
            "stop_loss": 0,
            "take_profit": 0,
        })
        return result

    def on_buy_filled(self, symbol, name, price, quantity, stop_loss, take_profit, strategy=""):
        """买入成交后更新状态"""
        self.positions[symbol] = {
            "name": name,
            "quantity": quantity,
            "cost": price,
            "stop_loss": stop_loss,
            "take_profit": take_profit,
            "strategy": strategy,
            "buy_date": datetime.now().strftime("%Y-%m-%d"),
        }
        record = TradeRecord(symbol, name, "BUY", price, quantity,
                             strategy=strategy, stop_loss=stop_loss, take_profit=take_profit)
        self.trade_history.append(record)
        self.save_history()
        logger.info(f"买入记录: {symbol} {name} {quantity}份 @ {price:.3f}")

    def on_sell_filled(self, symbol, name, price, quantity):
        """卖出成交后更新状态"""
        if symbol not in self.positions:
            return

        pos = self.positions[symbol]
        cost = pos["cost"]
        pnl = (price - cost) * quantity
        pnl_pct = (price - cost) / cost

        # 更新统计
        if pnl > 0:
            self.win_count += 1
            self.avg_win = (self.avg_win * (self.win_count - 1) + pnl_pct) / self.win_count
        else:
            self.loss_count += 1
            self.avg_loss = (self.avg_loss * (self.loss_count - 1) + pnl_pct) / self.loss_count

        self.total_pnl += pnl
        self.current_capital += pnl
        self.peak_capital = max(self.peak_capital, self.current_capital)

        record = TradeRecord(symbol, name, "SELL", price, quantity)
        record.pnl = pnl
        record.pnl_pct = pnl_pct
        record.status = "CLOSED"
        self.trade_history.append(record)

        del self.positions[symbol]
        self.save_history()
        logger.info(
            f"卖出记录: {symbol} {name} {quantity}份 @ {price:.3f}, "
            f"盈亏={pnl:+.0f}元({pnl_pct:+.1%})"
        )

    def check_stop_loss_take_profit(self, symbol: str, current_price: float) -> dict:
        """
        检查是否需要止损/止盈
        Returns: {"action": "HOLD"/"SELL", "reason": str}
        """
        if symbol not in self.positions:
            return {"action": "HOLD", "reason": "未持有"}

        pos = self.positions[symbol]
        cost = pos["cost"]
        pnl_pct = (current_price - cost) / cost

        # 止损检查
        if current_price <= pos["stop_loss"]:
            return {
                "action": "SELL",
                "reason": f"⚠️ 止损触发: 当前{current_price:.3f} ≤ 止损价{pos['stop_loss']:.3f} (亏损{pnl_pct:.1%})"
            }

        # 止盈检查
        if current_price >= pos["take_profit"]:
            return {
                "action": "SELL",
                "reason": f"✅ 止盈触发: 当前{current_price:.3f} ≥ 止盈价{pos['take_profit']:.3f} (盈利{pnl_pct:.1%})"
            }

        # 移动止盈：盈利超过触发线后，止损线上移到成本价
        if pnl_pct >= self.trailing_stop_trigger:
            new_stop = max(pos["stop_loss"], cost * 1.001)  # 至少保本
            if new_stop > pos["stop_loss"]:
                pos["stop_loss"] = round(new_stop, 3)
                logger.info(f"{symbol} 移动止盈: 止损线上移至 {pos['stop_loss']:.3f}")

        return {"action": "HOLD", "reason": f"持仓中, 盈亏{pnl_pct:+.1%}"}

    def get_portfolio_summary(self) -> dict:
        """获取组合摘要"""
        total_invested = sum(
            pos["quantity"] * pos["cost"] for pos in self.positions.values()
        )
        total_market_value = sum(
            pos["quantity"] * pos.get("current_price", pos["cost"])
            for pos in self.positions.values()
        )

        drawdown = (self.peak_capital - self.current_capital) / self.peak_capital
        total_trades = self.win_count + self.loss_count
        win_rate = self.win_count / total_trades if total_trades > 0 else 0

        return {
            "初始资金": f"{self.initial_capital:,.0f}",
            "当前资金": f"{self.current_capital:,.0f}",
            "总盈亏": f"{self.current_capital - self.initial_capital:+,.0f}",
            "总收益率": f"{(self.current_capital / self.initial_capital - 1):+.1%}",
            "当前回撤": f"{drawdown:.1%}",
            "持仓数": len(self.positions),
            "总仓位": f"{total_invested / self.current_capital:.1%}" if self.current_capital > 0 else "0%",
            "累计交易": total_trades,
            "胜率": f"{win_rate:.1%}",
            "盈亏比": f"{abs(self.avg_win / self.avg_loss):.2f}" if self.avg_loss != 0 else "N/A",
        }
