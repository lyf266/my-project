"""
数据获取模块 - 基于akshare获取A股/ETF实时和历史数据
"""
import akshare as ak
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import os
import json
import logging

logger = logging.getLogger(__name__)

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")


def ensure_data_dir():
    os.makedirs(DATA_DIR, exist_ok=True)


def fetch_etf_daily(symbol: str, days: int = 120) -> pd.DataFrame:
    """
    获取ETF日线数据

    Args:
        symbol: ETF代码，如 '512480'
        days: 获取天数，默认120天

    Returns:
        DataFrame with columns: date, open, high, low, close, volume, amount
    """
    try:
        end_date = datetime.now().strftime("%Y%m%d")
        start_date = (datetime.now() - timedelta(days=days + 30)).strftime("%Y%m%d")

        df = ak.fund_etf_hist_em(
            symbol=symbol,
            period="daily",
            start_date=start_date,
            end_date=end_date,
            adjust="qfq"  # 前复权
        )

        if df is None or df.empty:
            logger.warning(f"未获取到 {symbol} 的数据")
            return pd.DataFrame()

        # 标准化列名
        column_map = {
            "日期": "date",
            "开盘": "open",
            "收盘": "close",
            "最高": "high",
            "最低": "low",
            "成交量": "volume",
            "成交额": "amount",
            "振幅": "amplitude",
            "涨跌幅": "pct_change",
            "涨跌额": "change",
            "换手率": "turnover",
        }
        df = df.rename(columns=column_map)
        df["date"] = pd.to_datetime(df["date"])
        df = df.set_index("date").sort_index()

        # 只保留需要的列
        keep_cols = ["open", "high", "low", "close", "volume", "amount"]
        existing_cols = [c for c in keep_cols if c in df.columns]
        df = df[existing_cols]

        # 确保数值类型
        for col in existing_cols:
            df[col] = pd.to_numeric(df[col], errors="coerce")

        # 缓存到本地
        ensure_data_dir()
        cache_path = os.path.join(DATA_DIR, f"{symbol}_daily.csv")
        df.to_csv(cache_path)

        logger.info(f"获取 {symbol} 数据成功，共 {len(df)} 条记录")
        return df

    except Exception as e:
        logger.error(f"获取 {symbol} 数据失败: {e}")
        # 尝试从缓存加载
        cache_path = os.path.join(DATA_DIR, f"{symbol}_daily.csv")
        if os.path.exists(cache_path):
            logger.info(f"从缓存加载 {symbol} 数据")
            df = pd.read_csv(cache_path, index_col=0, parse_dates=[0])
            return df
        return pd.DataFrame()


def fetch_etf_realtime(symbol: str) -> dict:
    """
    获取ETF实时行情

    Returns:
        dict with: price, open, high, low, close, volume, amount, change_pct
    """
    try:
        df = ak.fund_etf_spot_em()
        row = df[df["代码"] == symbol]
        if row.empty:
            return {}
        r = row.iloc[0]
        return {
            "symbol": symbol,
            "name": r.get("名称", ""),
            "price": float(r.get("最新价", 0)),
            "open": float(r.get("今开", 0)),
            "high": float(r.get("最高", 0)),
            "low": float(r.get("最低", 0)),
            "close": float(r.get("昨收", 0)),
            "volume": float(r.get("成交量", 0)),
            "amount": float(r.get("成交额", 0)),
            "change_pct": float(r.get("涨跌幅", 0)),
            "change": float(r.get("涨跌额", 0)),
            "amplitude": float(r.get("振幅", 0)),
            "turnover": float(r.get("换手率", 0)),
        }
    except Exception as e:
        logger.error(f"获取 {symbol} 实时数据失败: {e}")
        return {}


def fetch_multiple_etfs(symbols: list, days: int = 120) -> dict:
    """
    批量获取多只ETF数据

    Returns:
        dict: {symbol: DataFrame}
    """
    result = {}
    for sym in symbols:
        df = fetch_etf_daily(sym, days)
        if not df.empty:
            result[sym] = df
    return result


def fetch_market_overview() -> dict:
    """
    获取市场整体概况（用于判断大盘环境）
    """
    overview = {}
    try:
        # 获取上证、深成、创业板指数
        indices = {"上证指数": "sh000001", "深证成指": "sz399001", "创业板指": "sz399006"}
        for name, code in indices.items():
            try:
                df = ak.stock_zh_a_daily(symbol=code, adjust="qfq")
                if df is not None and not df.empty:
                    latest = df.iloc[-1]
                    prev = df.iloc[-2] if len(df) > 1 else latest
                    overview[name] = {
                        "close": float(latest.get("close", 0)),
                        "change_pct": float(
                            (latest.get("close", 0) - prev.get("close", 0))
                            / prev.get("close", 1)
                            * 100
                        ),
                    }
            except Exception:
                pass
    except Exception as e:
        logger.error(f"获取市场概况失败: {e}")
    return overview
