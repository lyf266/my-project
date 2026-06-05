"""
策略引擎 - 信号生成
三种策略：箱体震荡 / 趋势突破 / 事件驱动
"""
import pandas as pd
import numpy as np
import logging
from indicators import compute_all_indicators

logger = logging.getLogger(__name__)


class Signal:
    """交易信号"""
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"

    def __init__(self, symbol: str, name: str, action: str, price: float,
                 confidence: float, reason: str, strategy: str,
                 stop_loss: float = 0, take_profit: float = 0,
                 position_pct: float = 0):
        self.symbol = symbol
        self.name = name
        self.action = action
        self.price = price
        self.confidence = confidence      # 信号置信度 0-1
        self.reason = reason
        self.strategy = strategy
        self.stop_loss = stop_loss
        self.take_profit = take_profit
        self.position_pct = position_pct  # 建议仓位比例

    def __repr__(self):
        return (f"Signal({self.symbol} {self.name} | {self.action} | "
                f"价格={self.price:.3f} | 置信度={self.confidence:.0%} | "
                f"策略={self.strategy} | {self.reason})")


class StrategyEngine:
    """策略引擎"""

    def __init__(self, config: dict):
        self.config = config
        self.indicator_cfg = config.get("indicators", {})
        self.risk_cfg = config.get("risk", {})

    def analyze(self, symbol: str, name: str, df: pd.DataFrame,
                strategy_type: str = "box_trend") -> Signal:
        """
        综合分析，生成交易信号

        Args:
            symbol: ETF代码
            name: ETF名称
            df: 历史数据
            strategy_type: 策略类型 (box / box_trend / event_box)

        Returns:
            Signal 对象
        """
        if df.empty or len(df) < 60:
            return Signal(symbol, name, Signal.HOLD, 0, 0, "数据不足", strategy_type)

        # 计算所有指标
        data = compute_all_indicators(df, self.indicator_cfg)
        latest = data.iloc[-1]
        prev = data.iloc[-2]

        current_price = latest["close"]

        if strategy_type == "box":
            return self._box_strategy(symbol, name, data, latest, prev, current_price)
        elif strategy_type == "box_trend":
            return self._box_trend_strategy(symbol, name, data, latest, prev, current_price)
        elif strategy_type == "event_box":
            return self._event_box_strategy(symbol, name, data, latest, prev, current_price)
        else:
            return Signal(symbol, name, Signal.HOLD, current_price, 0, "未知策略", strategy_type)

    def _box_strategy(self, symbol, name, data, latest, prev, price) -> Signal:
        """
        纯箱体策略：在支撑位买入，阻力位卖出
        核心逻辑：
        - 价格接近支撑位 + RSI超卖 + 缩量 → 买入
        - 价格接近阻力位 + RSI超买 + 放量 → 卖出
        """
        support = float(latest["support"])
        resistance = float(latest["resistance"])
        box_position = float(latest["box_position"])  # 0=支撑, 1=阻力
        rsi = float(latest["rsi"])
        vol_ratio = float(latest["vol_ratio"])
        boll_pctb = float(latest["boll_pctb"])
        macd_hist_v = float(latest["macd_hist"])
        prev_macd_hist_v = float(prev["macd_hist"])

        stop_loss_pct = self.risk_cfg.get("single_stop_loss", -0.05)
        take_profit_pct = self.risk_cfg.get("single_take_profit_box", 0.08)

        # 买入条件（至少满足3个）
        buy_score = 0
        buy_reasons = []

        if box_position <= 0.25:  # 价格在箱体下25%区域
            buy_score += 1
            buy_reasons.append(f"价格接近支撑位({support:.3f})")

        if rsi < self.indicator_cfg.get("rsi_oversold", 30):
            buy_score += 1
            buy_reasons.append(f"RSI超卖({rsi:.1f})")

        if boll_pctb < 0.2:  # 布林带%b接近下轨
            buy_score += 1
            buy_reasons.append(f"布林带低位({boll_pctb:.2f})")

        if vol_ratio < 0.8:  # 缩量（恐慌减弱）
            buy_score += 1
            buy_reasons.append(f"缩量({vol_ratio:.2f})")

        if macd_hist_v > prev_macd_hist_v and macd_hist_v < 0:
            buy_score += 1
            buy_reasons.append("MACD绿柱缩短")

        # 卖出条件
        sell_score = 0
        sell_reasons = []

        if box_position >= 0.75:
            sell_score += 1
            sell_reasons.append(f"价格接近阻力位({resistance:.3f})")

        if rsi > self.indicator_cfg.get("rsi_overbought", 70):
            sell_score += 1
            sell_reasons.append(f"RSI超买({rsi:.1f})")

        if boll_pctb > 0.8:
            sell_score += 1
            sell_reasons.append(f"布林带高位({boll_pctb:.2f})")

        if vol_ratio > 2.0:
            sell_score += 1
            sell_reasons.append(f"异常放量({vol_ratio:.2f})")

        if macd_hist_v < prev_macd_hist_v and macd_hist_v > 0:
            sell_score += 1
            sell_reasons.append("MACD红柱缩短")

        # 生成信号
        if buy_score >= 3:
            stop_loss = price * (1 + stop_loss_pct)
            take_profit = price * (1 + take_profit_pct)
            confidence = min(buy_score / 5, 1.0)
            return Signal(
                symbol, name, Signal.BUY, price, confidence,
                " + ".join(buy_reasons), "箱体策略",
                stop_loss, take_profit
            )
        elif sell_score >= 3:
            confidence = min(sell_score / 5, 1.0)
            return Signal(
                symbol, name, Signal.SELL, price, confidence,
                " + ".join(sell_reasons), "箱体策略"
            )
        else:
            return Signal(
                symbol, name, Signal.HOLD, price, 0,
                f"箱体位置{box_position:.0%}, RSI={rsi:.1f}, 量比={vol_ratio:.2f}",
                "箱体策略"
            )

    def _box_trend_strategy(self, symbol, name, data, latest, prev, price) -> Signal:
        """
        箱体+趋势混合策略：
        - 震荡期：做箱体
        - 突破期：追趋势
        """
        # 先判断是否在箱体震荡
        boll_width = latest["boll_width"]
        atr = latest["atr"]
        ma5 = latest["ma5"]
        ma20 = latest["ma20"]
        trend = latest["trend"]

        # 布林带收窄 = 震荡期
        boll_width_threshold = data["boll_width"].rolling(60).quantile(0.3).iloc[-1]
        is_consolidation = float(boll_width) < float(boll_width_threshold)

        if is_consolidation:
            # 震荡期 → 用箱体策略
            return self._box_strategy(symbol, name, data, latest, prev, price)
        else:
            # 趋势期 → 用趋势跟踪
            return self._trend_strategy(symbol, name, data, latest, prev, price)

    def _trend_strategy(self, symbol, name, data, latest, prev, price) -> Signal:
        """
        趋势跟踪策略：
        - 均线多头排列 + MACD金叉 + 放量 → 买入
        - 均线空头排列 + MACD死叉 → 卖出
        """
        ma5 = latest["ma5"]
        ma20 = latest["ma20"]
        ma60 = latest["ma60"]
        macd_val = latest["macd"]
        macd_sig = latest["macd_signal"]
        macd_hist = latest["macd_hist"]
        prev_macd_hist = prev["macd_hist"]
        vol_ratio = latest["vol_ratio"]
        trend = latest["trend"]

        stop_loss_pct = self.risk_cfg.get("single_stop_loss", -0.05)
        take_profit_pct = self.risk_cfg.get("single_take_profit_trend", 0.15)

        buy_score = 0
        buy_reasons = []

        ma5_v = float(ma5)
        ma20_v = float(ma20)
        ma60_v = float(ma60)
        macd_hist_v = float(macd_hist)
        prev_macd_hist_v = float(prev_macd_hist)
        vol_ratio_v = float(vol_ratio)

        if ma5_v > ma20_v and ma20_v > ma60_v:
            buy_score += 2
            buy_reasons.append("均线多头排列")
        elif ma5_v > ma20_v:
            buy_score += 1
            buy_reasons.append("短期均线在上")

        if macd_hist_v > 0 and prev_macd_hist_v <= 0:
            buy_score += 2
            buy_reasons.append("MACD金叉")
        elif macd_hist_v > prev_macd_hist_v and macd_hist_v > 0:
            buy_score += 1
            buy_reasons.append("MACD红柱放大")

        if vol_ratio_v > 1.5:
            buy_score += 1
            buy_reasons.append(f"放量({vol_ratio_v:.2f})")

        sell_score = 0
        sell_reasons = []

        if ma5_v < ma20_v and ma20_v < ma60_v:
            sell_score += 2
            sell_reasons.append("均线空头排列")
        elif ma5_v < ma20_v:
            sell_score += 1
            sell_reasons.append("短期均线在下")

        if macd_hist_v < 0 and prev_macd_hist_v >= 0:
            sell_score += 2
            sell_reasons.append("MACD死叉")
        elif macd_hist_v < prev_macd_hist_v and macd_hist_v < 0:
            sell_score += 1
            sell_reasons.append("MACD绿柱放大")

        if buy_score >= 3:
            stop_loss = price * (1 + stop_loss_pct)
            take_profit = price * (1 + take_profit_pct)
            return Signal(
                symbol, name, Signal.BUY, price, min(buy_score / 6, 1.0),
                " + ".join(buy_reasons), "趋势策略",
                stop_loss, take_profit
            )
        elif sell_score >= 3:
            return Signal(
                symbol, name, Signal.SELL, price, min(sell_score / 6, 1.0),
                " + ".join(sell_reasons), "趋势策略"
            )
        else:
            return Signal(
                symbol, name, Signal.HOLD, price, 0,
                f"趋势={trend}, MACD柱={macd_hist:.4f}, 量比={vol_ratio:.2f}",
                "趋势策略"
            )

    def _event_box_strategy(self, symbol, name, data, latest, prev, price) -> Signal:
        """
        事件驱动+箱体策略：
        - 在箱体策略基础上，加入事件驱动加分
        - 大幅低开/高开后的回归交易
        """
        # 先获取箱体信号
        base_signal = self._box_strategy(symbol, name, data, latest, prev, price)

        # 事件驱动加分
        pct_change = latest.get("pct_change", 0)
        if abs(pct_change) > 3:
            # 大幅波动后回归
            if pct_change < -3 and base_signal.action == Signal.BUY:
                base_signal.confidence = min(base_signal.confidence + 0.15, 1.0)
                base_signal.reason += f" + 大跌{pct_change:.1f}%后反弹"
            elif pct_change > 3 and base_signal.action == Signal.SELL:
                base_signal.confidence = min(base_signal.confidence + 0.15, 1.0)
                base_signal.reason += f" + 大涨{pct_change:.1f}%后回调"

        return base_signal
