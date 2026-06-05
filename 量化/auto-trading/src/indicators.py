"""
技术指标计算模块
"""
import pandas as pd
import numpy as np


def sma(series: pd.Series, period: int) -> pd.Series:
    """简单移动平均"""
    return series.rolling(window=period).mean()


def ema(series: pd.Series, period: int) -> pd.Series:
    """指数移动平均"""
    return series.ewm(span=period, adjust=False).mean()


def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """
    相对强弱指数 RSI
    - RSI < 30: 超卖（买入信号区）
    - RSI > 70: 超买（卖出信号区）
    """
    delta = series.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)
    avg_gain = gain.rolling(window=period).mean()
    avg_loss = loss.rolling(window=period).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def bollinger_bands(
    series: pd.Series, period: int = 20, num_std: float = 2.0
) -> tuple:
    """
    布林带
    Returns: (upper, middle, lower, bandwidth, pct_b)
    """
    middle = sma(series, period)
    std = series.rolling(window=period).std()
    upper = middle + num_std * std
    lower = middle - num_std * std
    bandwidth = (upper - lower) / middle  # 带宽
    pct_b = (series - lower) / (upper - lower)  # %B指标 (0-1, >1突破上轨, <0突破下轨)
    return upper, middle, lower, bandwidth, pct_b


def macd(
    series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9
) -> tuple:
    """
    MACD
    Returns: (macd_line, signal_line, histogram)
    """
    ema_fast = ema(series, fast)
    ema_slow = ema(series, slow)
    macd_line = ema_fast - ema_slow
    signal_line = ema(macd_line, signal)
    histogram = macd_line - signal_line
    return macd_line, signal_line, histogram


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """
    平均真实波幅 ATR - 用于衡量波动率
    """
    high = df["high"]
    low = df["low"]
    close = df["close"]
    tr1 = high - low
    tr2 = (high - close.shift(1)).abs()
    tr3 = (low - close.shift(1)).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(window=period).mean()


def volume_ratio(volume: pd.Series, period: int = 20) -> pd.Series:
    """
    量比 = 当日成交量 / N日平均成交量
    - 量比 > 2: 放量
    - 量比 < 0.5: 缩量
    """
    return volume / volume.rolling(window=period).mean()


def find_support_resistance(
    df: pd.DataFrame, period: int = 20, tolerance: float = 0.02
) -> tuple:
    """
    识别支撑位和阻力位（用于箱体策略）
    Returns: (support, resistance, is_in_box)
    """
    recent = df.tail(period)
    resistance = recent["high"].max()
    support = recent["low"].min()
    current = df["close"].iloc[-1]
    box_height = resistance - support

    if box_height > 0:
        position_in_box = (current - support) / box_height
    else:
        position_in_box = 0.5

    return support, resistance, position_in_box


def compute_all_indicators(df: pd.DataFrame, config: dict) -> pd.DataFrame:
    """
    计算所有技术指标，添加到DataFrame

    Args:
        df: 包含 OHLCV 的 DataFrame
        config: settings.yaml 中的 indicators 配置

    Returns:
        添加了所有指标列的 DataFrame
    """
    result = df.copy()
    close = result["close"]
    high = result["high"]
    low = result["low"]
    volume = result["volume"]

    # 均线
    result["ma5"] = sma(close, config.get("ma_short", 5))
    result["ma20"] = sma(close, config.get("ma_mid", 20))
    result["ma60"] = sma(close, config.get("ma_long", 60))

    # RSI
    result["rsi"] = rsi(close, config.get("rsi_period", 14))

    # 布林带
    boll_period = config.get("boll_period", 20)
    boll_std = config.get("boll_std", 2.0)
    result["boll_upper"], result["boll_mid"], result["boll_lower"], \
        result["boll_width"], result["boll_pctb"] = bollinger_bands(close, boll_period, boll_std)

    # MACD
    result["macd"], result["macd_signal"], result["macd_hist"] = macd(
        close,
        config.get("macd_fast", 12),
        config.get("macd_slow", 26),
        config.get("macd_signal", 9),
    )

    # ATR
    result["atr"] = atr(result)

    # 量比
    result["vol_ratio"] = volume_ratio(volume, config.get("volume_ma", 20))

    # 箱体位置
    box_period = config.get("box_period", 20)
    support, resistance, position = find_support_resistance(result, box_period)
    result["support"] = support
    result["resistance"] = resistance
    result["box_position"] = position

    # 均线趋势方向
    result["trend"] = 0
    result.loc[result["ma5"] > result["ma20"], "trend"] = 1
    result.loc[result["ma5"] < result["ma20"], "trend"] = -1

    return result
