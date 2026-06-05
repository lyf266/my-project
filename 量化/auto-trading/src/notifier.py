"""
信号推送模块 - 控制台输出 + 日志 + 可选微信/邮件推送
"""
import logging
import os
from datetime import datetime
from tabulate import tabulate
from colorama import init, Fore, Style

init(autoreset=True)

logger = logging.getLogger(__name__)


class Notifier:
    """信号通知器"""

    def __init__(self):
        self.log_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
        os.makedirs(self.log_dir, exist_ok=True)

    def print_header(self, title: str):
        """打印标题"""
        print(f"\n{'='*60}")
        print(f"  {title}")
        print(f"  时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"{'='*60}")

    def print_signal(self, signal, position_result: dict = None):
        """打印交易信号"""
        action = signal.action if hasattr(signal, 'action') else signal.get('action', 'HOLD')

        if action == "BUY":
            color = Fore.GREEN
            icon = "🟢 买入"
        elif action == "SELL":
            color = Fore.RED
            icon = "🔴 卖出"
        else:
            color = Fore.YELLOW
            icon = "🟡 持有"

        name = signal.name if hasattr(signal, 'name') else signal.get('name', '')
        symbol = signal.symbol if hasattr(signal, 'symbol') else signal.get('symbol', '')
        price = signal.price if hasattr(signal, 'price') else signal.get('price', 0)
        confidence = signal.confidence if hasattr(signal, 'confidence') else signal.get('confidence', 0)
        reason = signal.reason if hasattr(signal, 'reason') else signal.get('reason', '')
        strategy = signal.strategy if hasattr(signal, 'strategy') else signal.get('strategy', '')

        print(f"\n{color}{icon} {symbol} {name}")
        print(f"  当前价格: {price:.3f}")
        print(f"  置信度:   {confidence:.0%}")
        print(f"  策略:     {strategy}")
        print(f"  原因:     {reason}")

        if position_result and position_result.get("can_trade"):
            print(f"  {Fore.CYAN}操作建议:")
            print(f"    方向:   {position_result['action']}")
            print(f"    数量:   {position_result['quantity']}份 ({position_result['quantity']//100}手)")
            print(f"    金额:   {position_result['amount']:,.0f}元")
            if position_result.get('stop_loss'):
                print(f"    止损价: {position_result['stop_loss']:.3f}")
            if position_result.get('take_profit'):
                print(f"    止盈价: {position_result['take_profit']:.3f}")
            print(f"    理由:   {position_result['reason']}")
        elif position_result:
            print(f"  {Fore.RED}不操作: {position_result.get('reason', '')}")

        print(Style.RESET_ALL)

    def print_portfolio(self, summary: dict, positions: dict):
        """打印组合概况"""
        print(f"\n{Fore.CYAN}{'─'*60}")
        print(f"  📊 组合概况")
        print(f"{'─'*60}")

        for key, value in summary.items():
            print(f"  {key}: {value}")

        if positions:
            print(f"\n  📋 当前持仓:")
            rows = []
            for sym, pos in positions.items():
                rows.append([
                    sym,
                    pos.get("name", ""),
                    f"{pos['cost']:.3f}",
                    pos["quantity"],
                    f"{pos['quantity'] * pos['cost']:,.0f}",
                    f"{pos['stop_loss']:.3f}",
                    f"{pos['take_profit']:.3f}",
                ])
            headers = ["代码", "名称", "成本价", "数量", "成本金额", "止损价", "止盈价"]
            print(tabulate(rows, headers=headers, tablefmt="simple_outline"))
        else:
            print(f"\n  当前无持仓")

        print(Style.RESET_ALL)

    def print_market_overview(self, overview: dict):
        """打印市场概况"""
        print(f"\n{Fore.CYAN}📈 大盘概况:")
        for name, data in overview.items():
            pct = data.get("change_pct", 0)
            color = Fore.RED if pct > 0 else Fore.GREEN if pct < 0 else Fore.WHITE
            print(f"  {name}: {data.get('close', 0):.2f} ({color}{pct:+.2f}%{Style.RESET_ALL})")
        print(Style.RESET_ALL)

    def print_scan_summary(self, signals: list):
        """打印扫描摘要"""
        buy_signals = [s for s in signals if (s.action if hasattr(s, 'action') else s.get('action')) == "BUY"]
        sell_signals = [s for s in signals if (s.action if hasattr(s, 'action') else s.get('action')) == "SELL"]
        hold_signals = [s for s in signals if (s.action if hasattr(s, 'action') else s.get('action')) == "HOLD"]

        print(f"\n{Fore.CYAN}📡 扫描摘要: 共{len(signals)}只标的")
        print(f"  🟢 买入信号: {len(buy_signals)}")
        print(f"  🔴 卖出信号: {len(sell_signals)}")
        print(f"  🟡 持有观望: {len(hold_signals)}")
        print(Style.RESET_ALL)

        if buy_signals:
            print(f"\n{Fore.GREEN}⭐ 重点关注（买入信号）:")
            for s in sorted(buy_signals, key=lambda x: x.confidence if hasattr(x, 'confidence') else x.get('confidence', 0), reverse=True):
                conf = s.confidence if hasattr(s, 'confidence') else s.get('confidence', 0)
                name = s.name if hasattr(s, 'name') else s.get('name', '')
                symbol = s.symbol if hasattr(s, 'symbol') else s.get('symbol', '')
                reason = s.reason if hasattr(s, 'reason') else s.get('reason', '')
                print(f"  {symbol} {name} | 置信度{conf:.0%} | {reason}")
        print(Style.RESET_ALL)
