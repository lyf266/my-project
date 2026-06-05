"""
定时调度模块 - 盘中扫描 + 收盘后复盘
"""
import schedule
import time
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


class TradingScheduler:
    """交易调度器"""

    def __init__(self, config: dict, scan_func, review_func):
        """
        Args:
            config: settings配置
            scan_func: 扫描函数 (被定时调用)
            review_func: 复盘函数 (收盘后调用)
        """
        self.config = config
        self.scan_func = scan_func
        self.review_func = review_func
        self.schedule_cfg = config.get("schedule", {})

    def setup(self):
        """设置定时任务"""
        market_open = self.schedule_cfg.get("market_open", "09:30")
        market_close = self.schedule_cfg.get("market_close", "15:00")
        pre_market = self.schedule_cfg.get("pre_market_scan", "09:15")
        post_market = self.schedule_cfg.get("post_market_review", "15:15")
        interval = self.config.get("scan", {}).get("intra_interval_min", 15)

        # 盘前扫描
        schedule.every().day.at(pre_market).do(self._run_scan, "盘前扫描")

        # 盘中定时扫描（交易时间内）
        # 上午: 9:30-11:30
        t = "09:45"
        while t < "11:30":
            schedule.every().day.at(t).do(self._run_scan, f"盘中扫描({t})")
            # 增加interval分钟
            h, m = t.split(":")
            m = int(m) + interval
            h = int(h) + m // 60
            m = m % 60
            t = f"{h:02d}:{m:02d}"

        # 下午: 13:00-15:00
        t = "13:00"
        while t < "15:00":
            schedule.every().day.at(t).do(self._run_scan, f"盘中扫描({t})")
            h, m = t.split(":")
            m = int(m) + interval
            h = int(h) + m // 60
            m = m % 60
            t = f"{h:02d}:{m:02d}"

        # 收盘后复盘
        schedule.every().day.at(post_market).do(self._run_review)

        logger.info(f"定时任务已设置: 盘前{pre_market}, 盘中每{interval}分钟, 复盘{post_market}")

    def _run_scan(self, label=""):
        """执行扫描"""
        now = datetime.now().strftime("%H:%M")
        logger.info(f"开始{label} [{now}]")
        try:
            self.scan_func()
        except Exception as e:
            logger.error(f"{label}执行失败: {e}")

    def _run_review(self):
        """执行复盘"""
        logger.info("开始收盘后复盘")
        try:
            self.review_func()
        except Exception as e:
            logger.error(f"复盘执行失败: {e}")

    def run(self):
        """启动调度器（阻塞运行）"""
        self.setup()
        logger.info("调度器已启动，等待执行任务...")
        print("⏰ 自动化交易系统运行中...")
        print("   按 Ctrl+C 停止\n")

        try:
            while True:
                schedule.run_pending()
                time.sleep(30)  # 每30秒检查一次
        except KeyboardInterrupt:
            logger.info("调度器已停止")
            print("\n调度器已停止")

    def run_once(self):
        """立即执行一次扫描（非定时模式）"""
        self._run_scan("手动扫描")
