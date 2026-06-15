# -*- coding: utf-8 -*-
"""
加密货币合约实时监控
监控功能：
1. 5分钟内价格波动超过指定阈值报警
2. 资金费率超过阈值报警
3. 推送到企业微信
"""

import ccxt
import time
import requests
from datetime import datetime
from collections import deque
from config import *


class WeChatNotifier:
    """企业微信通知器"""
    
    @staticmethod
    def send(message):
        """发送企业微信消息"""
        if not ENABLE_WECHAT:
            return False
        
        try:
            data = {
                "msgtype": "text",
                "text": {
                    "content": message
                }
            }
            proxies = PROXY if USE_PROXY else None
            response = requests.post(
                WECHAT_WEBHOOK, 
                json=data, 
                timeout=10,
                proxies=proxies
            )
            if response.status_code == 200:
                result = response.json()
                if result.get('errcode') == 0:
                    print("✅ 企业微信推送成功")
                    return True
                else:
                    print(f"❌ 企业微信推送失败: {result}")
            else:
                print(f"❌ 企业微信推送失败: HTTP {response.status_code}")
        except Exception as e:
            print(f"❌ 企业微信推送异常: {e}")
        return False


class PriceMonitor:
    """价格波动监控器"""
    
    def __init__(self, window_minutes=5):
        self.window_minutes = window_minutes
        self.window_seconds = window_minutes * 60
        # 使用deque存储 (timestamp, price) 元组
        self.price_history = deque()
        self.last_alert_time = 0
        
    def add_price(self, price, timestamp=None):
        """添加价格数据"""
        if timestamp is None:
            timestamp = time.time()
        
        self.price_history.append((timestamp, price))
        self._cleanup_old_data(timestamp)
        
    def _cleanup_old_data(self, current_time):
        """清理过期数据"""
        cutoff_time = current_time - self.window_seconds
        while self.price_history and self.price_history[0][0] < cutoff_time:
            self.price_history.popleft()
    
    def get_price_change(self):
        """计算时间窗口内的价格变化"""
        if len(self.price_history) < 2:
            return None, None, None
        
        # 获取最早和最新价格
        oldest_time, oldest_price = self.price_history[0]
        newest_time, newest_price = self.price_history[-1]
        
        # 计算时间窗口内的最高和最低价
        prices = [p for _, p in self.price_history]
        high_price = max(prices)
        low_price = min(prices)
        
        # 计算波动幅度（最高-最低）/最低 * 100
        if low_price > 0:
            volatility = ((high_price - low_price) / low_price) * 100
        else:
            volatility = 0
        
        # 计算价格变化率
        if oldest_price > 0:
            change_rate = ((newest_price - oldest_price) / oldest_price) * 100
        else:
            change_rate = 0
        
        return volatility, change_rate, newest_price
    
    def check_alert(self):
        """检查是否需要报警"""
        current_time = time.time()
        
        # 检查冷却期
        if current_time - self.last_alert_time < ALERT_COOLDOWN:
            return None
        
        volatility, change_rate, current_price = self.get_price_change()
        
        if volatility is None:
            return None
        
        # 检查波动是否超过阈值
        if volatility >= PRICE_CHANGE_THRESHOLD:
            self.last_alert_time = current_time
            
            prices = [p for _, p in self.price_history]
            high_price = max(prices)
            low_price = min(prices)
            
            if change_rate > 0:
                direction = "📈 上涨"
                direction_text = f"上涨 {abs(change_rate):.2f}%"
            else:
                direction = "📉 下跌"
                direction_text = f"下跌 {abs(change_rate):.2f}%"
            
            message = f"""
🚨 【{SYMBOL} 价格异动预警】
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
💰 交易对: {SYMBOL}
{direction} {abs(change_rate):.2f}%
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📊 {self.window_minutes}分钟内{direction_text}
• 当前价格: ${current_price:.6f}
• 最高价格: ${high_price:.6f}
• 最低价格: ${low_price:.6f}

⚠️ 预警阈值: {PRICE_CHANGE_THRESHOLD}%
⏰ 时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
            """.strip()
            
            return message
        
        return None


class FundingRateMonitor:
    """资金费率监控器"""
    
    def __init__(self):
        self.last_alert_time = 0
        self.last_funding_rate = None
        
    def check_funding_rate(self, funding_rate, next_funding_time):
        """检查资金费率是否超过阈值"""
        current_time = time.time()
        
        # 检查冷却期
        if current_time - self.last_alert_time < ALERT_COOLDOWN:
            return None
        
        self.last_funding_rate = funding_rate
        
        # 检查是否超过正向阈值
        if funding_rate >= FUNDING_RATE_THRESHOLD:
            self.last_alert_time = current_time
            rate_type = "🔴 极高正费率"
            suggestion = "空头有优势，可能有下跌风险"
        # 检查是否超过负向阈值
        elif funding_rate <= FUNDING_RATE_NEGATIVE_THRESHOLD:
            self.last_alert_time = current_time
            rate_type = "🟢 极低负费率"
            suggestion = "多头有优势，可能有上涨机会"
        else:
            return None
        
        # 计算下次结算时间
        if next_funding_time:
            next_time = datetime.fromtimestamp(next_funding_time / 1000)
            next_time_str = next_time.strftime('%Y-%m-%d %H:%M:%S')
        else:
            next_time_str = "未知"
        
        message = f"""
🚨 【{SYMBOL} 资金费率预警】
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
💰 交易对: {SYMBOL}
⚡ 预警类型: {rate_type}

📊 费率详情:
• 当前费率: {funding_rate*100:.4f}%
• 预警阈值: ±{FUNDING_RATE_THRESHOLD*100:.2f}%
• 下次结算: {next_time_str}

💡 市场解读: {suggestion}
⏰ 时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
        """.strip()
        
        return message


class CryptoMonitor:
    """加密货币合约监控器"""
    
    def __init__(self):
        self.price_monitor = PriceMonitor(window_minutes=PRICE_WINDOW_MINUTES)
        self.funding_monitor = FundingRateMonitor()
        self.notifier = WeChatNotifier()
        self.exchange = None
        self.symbol = f"{SYMBOL.replace('USDT', '')}/USDT:USDT"  # 转换为ccxt格式
        self.check_interval = 5  # 每5秒检查一次价格
        self.funding_check_interval = 60  # 每60秒检查一次资金费率
        self.last_funding_check = 0
        
    def init_exchange(self):
        """初始化交易所连接"""
        config = {
            'enableRateLimit': True,
            'timeout': 30000,
            'options': {'defaultType': 'future'},
        }
        if USE_PROXY:
            config['proxies'] = PROXY
        
        self.exchange = ccxt.binance(config)
        print(f"✅ 已连接到币安合约市场")
    
    def fetch_current_price(self):
        """获取当前价格"""
        try:
            ticker = self.exchange.fetch_ticker(self.symbol)
            return ticker.get('last', 0), ticker.get('timestamp', time.time() * 1000)
        except Exception as e:
            print(f"❌ 获取价格失败: {e}")
            return None, None
    
    def check_funding_rate(self):
        """检查资金费率"""
        try:
            funding = self.exchange.fetch_funding_rate(self.symbol)
            
            if funding and 'fundingRate' in funding:
                funding_rate = funding['fundingRate']
                next_funding_time = funding.get('fundingTimestamp', 0)
                
                if ENABLE_DEBUG:
                    print(f"📊 资金费率: {funding_rate*100:.4f}%")
                
                # 检查资金费率警报
                alert_msg = self.funding_monitor.check_funding_rate(funding_rate, next_funding_time)
                if alert_msg:
                    print("\n" + "="*60)
                    print(alert_msg)
                    print("="*60 + "\n")
                    self.notifier.send(alert_msg)
                    
        except Exception as e:
            print(f"❌ 获取资金费率异常: {e}")
    
    def run(self):
        """运行监控"""
        print("\n" + "="*60)
        print(f"� 加密货币合约监控系统启动")
        print(f"📊 监控交易对: {self.symbol}")
        print(f"⚡ 价格波动阈值: {PRICE_CHANGE_THRESHOLD}% / {PRICE_WINDOW_MINUTES}分钟")
        print(f"💰 资金费率阈值: ±{FUNDING_RATE_THRESHOLD*100:.2f}%")
        print(f"📱 企业微信推送: {'已启用' if ENABLE_WECHAT else '已禁用'}")
        print(f"⏱️  检查间隔: {self.check_interval}秒")
        print("="*60 + "\n")
        
        # 初始化交易所
        self.init_exchange()
        
        last_print_time = 0
        
        try:
            while True:
                current_time = time.time()
                
                # 获取当前价格
                price, timestamp = self.fetch_current_price()
                
                if price and price > 0:
                    ts = timestamp / 1000 if timestamp else current_time
                    self.price_monitor.add_price(price, ts)
                    
                    # 检查价格波动警报
                    alert_msg = self.price_monitor.check_alert()
                    if alert_msg:
                        print("\n" + "="*60)
                        print(alert_msg)
                        print("="*60 + "\n")
                        self.notifier.send(alert_msg)
                    
                    # 定期打印当前状态（每30秒）
                    if ENABLE_DEBUG and current_time - last_print_time >= 30:
                        volatility, change_rate, _ = self.price_monitor.get_price_change()
                        if volatility is not None:
                            direction = "📈上涨" if change_rate > 0 else "📉下跌"
                            print(f"💵 {SYMBOL}: ${price:.6f} | {PRICE_WINDOW_MINUTES}分钟{direction}: {abs(change_rate):.2f}%")
                        else:
                            print(f"💵 {SYMBOL}: ${price:.6f} | 数据收集中...")
                        last_print_time = current_time
                
                # 定期检查资金费率
                if current_time - self.last_funding_check >= self.funding_check_interval:
                    self.check_funding_rate()
                    self.last_funding_check = current_time
                
                time.sleep(self.check_interval)
                
        except KeyboardInterrupt:
            print("\n⏹️ 监控已停止")


def main():
    """主函数"""
    monitor = CryptoMonitor()
    monitor.run()


if __name__ == "__main__":
    main()
