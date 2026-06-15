import os
import asyncio
import ccxt.pro as ccxtpro
import ccxt
from datetime import datetime
import requests
import json
import time
from collections import deque
import pandas as pd

# Binance API 配置
API_KEY = os.getenv("BINANCE_API_KEY", "")
SECRET = os.getenv("BINANCE_API_SECRET", "")

PROXY = {
    'http': 'http://127.0.0.1:7897',
    'https': 'http://127.0.0.1:7897',
}
USE_PROXY = True 

# 监控配置
MONITOR_ALL_SYMBOLS = True  # 监控全市场合约币种
SYMBOL = 'BTC/USDT'  # 单币种监控的交易对（当MONITOR_ALL_SYMBOLS=False时使用）
TIMEFRAME = '15m'  # 时间周期：15分钟
PRICE_CHANGE_THRESHOLD = 10.0  # 价格波动阈值（百分比），例如 10.0 表示 10%
CHECK_INTERVAL = 60  # 检查间隔（秒）
MIN_VOLUME_USDT = 1000000  # 最小24小时成交量（USDT），过滤低流动性币种
alert_cooldown=1200  # 多币种监控时每个币种警报冷却时间（秒），例如 1200 表示20分钟
# 资金费率监控配置
ENABLE_FUNDING_RATE_MONITOR = True  # 是否启用资金费率监控
FUNDING_RATE_THRESHOLD = 0.1  # 资金费率异常阈值（%），例如 0.1 表示 ±0.1%

# 推送配置
ENABLE_WECHAT = True  # ✅ 已启用
WECHAT_WEBHOOK = os.getenv("WECHAT_WEBHOOK", "")

ENABLE_DINGTALK = False  # 是否启用钉钉推送
DINGTALK_WEBHOOK = "https://oapi.dingtalk.com/robot/send?access_token=YOUR_TOKEN"
DINGTALK_SECRET = ""  # 钉钉加签密钥（如果启用）

ENABLE_EMAIL = False  # 是否启用邮件推送
EMAIL_CONFIG = {
    'smtp_server': 'smtp.gmail.com',
    'smtp_port': 587,
    'sender': 'your_email@gmail.com',
    'password': 'your_password',
    'receiver': 'receiver@example.com'
}

ENABLE_TELEGRAM = False  # 是否启用Telegram推送
TELEGRAM_BOT_TOKEN = "YOUR_BOT_TOKEN"
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

ENABLE_CONSOLE = True  # 是否启用控制台输出

# ==================== 推送功能实现 ====================

class NotificationManager:
    """通知管理器"""
    
    @staticmethod
    def send_wechat(message):
        """企业微信推送"""
        if not ENABLE_WECHAT:
            return
        try:
            data = {
                "msgtype": "text",
                "text": {
                    "content": message
                }
            }
            response = requests.post(WECHAT_WEBHOOK, json=data, timeout=10)
            if response.status_code == 200:
                print("✅ 企业微信推送成功")
            else:
                print(f"❌ 企业微信推送失败: {response.text}")
        except Exception as e:
            print(f"❌ 企业微信推送异常: {e}")
    
    @staticmethod
    def send_dingtalk(message):
        """钉钉推送"""
        if not ENABLE_DINGTALK:
            return
        try:
            data = {
                "msgtype": "text",
                "text": {
                    "content": message
                }
            }
            
            # 如果启用了加签
            if DINGTALK_SECRET:
                import hmac
                import hashlib
                import base64
                import urllib.parse
                
                timestamp = str(round(time.time() * 1000))
                secret_enc = DINGTALK_SECRET.encode('utf-8')
                string_to_sign = '{}\n{}'.format(timestamp, DINGTALK_SECRET)
                string_to_sign_enc = string_to_sign.encode('utf-8')
                hmac_code = hmac.new(secret_enc, string_to_sign_enc, digestmod=hashlib.sha256).digest()
                sign = urllib.parse.quote_plus(base64.b64encode(hmac_code))
                webhook_url = f"{DINGTALK_WEBHOOK}&timestamp={timestamp}&sign={sign}"
            else:
                webhook_url = DINGTALK_WEBHOOK
            
            response = requests.post(webhook_url, json=data, timeout=10)
            if response.status_code == 200:
                print("✅ 钉钉推送成功")
            else:
                print(f"❌ 钉钉推送失败: {response.text}")
        except Exception as e:
            print(f"❌ 钉钉推送异常: {e}")
    
    @staticmethod
    def send_email(subject, message):
        """邮件推送"""
        if not ENABLE_EMAIL:
            return
        try:
            import smtplib
            from email.mime.text import MIMEText
            from email.mime.multipart import MIMEMultipart
            
            msg = MIMEMultipart()
            msg['From'] = EMAIL_CONFIG['sender']
            msg['To'] = EMAIL_CONFIG['receiver']
            msg['Subject'] = subject
            
            msg.attach(MIMEText(message, 'plain', 'utf-8'))
            
            server = smtplib.SMTP(EMAIL_CONFIG['smtp_server'], EMAIL_CONFIG['smtp_port'])
            server.starttls()
            server.login(EMAIL_CONFIG['sender'], EMAIL_CONFIG['password'])
            server.send_message(msg)
            server.quit()
            print("✅ 邮件推送成功")
        except Exception as e:
            print(f"❌ 邮件推送异常: {e}")
    
    @staticmethod
    def send_telegram(message):
        """Telegram推送"""
        if not ENABLE_TELEGRAM:
            return
        try:
            url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
            data = {
                "chat_id": TELEGRAM_CHAT_ID,
                "text": message,
                "parse_mode": "HTML"
            }
            response = requests.post(url, json=data, timeout=10)
            if response.status_code == 200:
                print("✅ Telegram推送成功")
            else:
                print(f"❌ Telegram推送失败: {response.text}")
        except Exception as e:
            print(f"❌ Telegram推送异常: {e}")
    
    @staticmethod
    def send_console(message):
        """控制台输出"""
        if ENABLE_CONSOLE:
            print("\n" + "="*60)
            print(message)
            print("="*60 + "\n")
    
    @classmethod
    def notify_all(cls, message, subject="币安价格波动提醒"):
        """发送所有已启用的通知"""
        cls.send_console(message)
        cls.send_wechat(message)
        cls.send_dingtalk(message)
        cls.send_email(subject, message)
        cls.send_telegram(message)


# ==================== 价格监控器 ====================

class PriceMonitor:
    """价格监控器"""
    
    def __init__(self, symbol, timeframe, threshold):
        self.symbol = symbol
        self.timeframe = timeframe
        self.threshold = threshold
        self.exchange = None
        self.last_alert_time = 0
        self.alert_cooldown = 300  # 5分钟内不重复推送相同类型的警报
        self.price_history = deque(maxlen=100)  # 保存最近100个价格数据
        
    def init_exchange(self):
        """初始化交易所连接"""
        config = {
            'enableRateLimit': True,
            'timeout': 30000,
            # 价格监控不需要API密钥，使用公共API即可
            # 如果需要访问账户信息，取消下面两行注释
            # 'apiKey': API_KEY,
            # 'secret': SECRET,
        }
        
        if USE_PROXY:
            config['proxies'] = PROXY
        
        self.exchange = ccxt.binance(config)
        # 不加载完整市场信息，避免调用需要签名的API
        # self.exchange.load_markets()
        print(f"✅ 已连接到币安交易所（公共API模式）")
    
    def calculate_price_change(self, current_price, previous_price):
        """计算价格变动百分比"""
        if previous_price == 0:
            return 0
        return ((current_price - previous_price) / previous_price) * 100
    
    def fetch_latest_kline(self):
        """获取最新的K线数据"""
        try:
            # 获取最近2根K线
            ohlcv = self.exchange.fetch_ohlcv(self.symbol, self.timeframe, limit=2)
            if len(ohlcv) >= 2:
                # 倒数第二根K线（已完成的K线）
                prev_candle = ohlcv[-2]
                # 最新K线
                current_candle = ohlcv[-1]
                
                prev_close = prev_candle[4]  # 收盘价
                current_close = current_candle[4]  # 当前价格
                current_open = current_candle[1]  # 开盘价
                current_high = current_candle[2]  # 最高价
                current_low = current_candle[3]  # 最低价
                
                return {
                    'timestamp': current_candle[0],
                    'open': current_open,
                    'high': current_high,
                    'low': current_low,
                    'close': current_close,
                    'prev_close': prev_close,
                }
            return None
        except Exception as e:
            print(f"❌ 获取K线数据失败: {e}")
            return None
    
    def check_price_change(self, kline_data):
        """检查价格变动是否超过阈值"""
        if not kline_data:
            return
        
        current_price = kline_data['close']
        prev_price = kline_data['prev_close']
        
        # 保存价格历史
        self.price_history.append({
            'timestamp': kline_data['timestamp'],
            'price': current_price
        })
        
        # 计算价格变动
        price_change = self.calculate_price_change(current_price, prev_price)
        abs_change = abs(price_change)
        
        # 计算当前K线的波动幅度（最高-最低）
        candle_range = ((kline_data['high'] - kline_data['low']) / kline_data['low']) * 100
        
        current_time = time.time()
        timestamp_str = datetime.fromtimestamp(kline_data['timestamp'] / 1000).strftime('%Y-%m-%d %H:%M:%S')
        
        # 状态信息
        status = f"""
📊 {self.symbol} 价格监控 - {timestamp_str}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
💰 当前价格: ${current_price:,.2f}
📈 前周期价格: ${prev_price:,.2f}
📊 价格变动: {price_change:+.2f}%
📏 K线波动: {candle_range:.2f}%
🎯 监控阈值: ±{self.threshold}%
        """
        
        # 如果价格变动超过阈值
        if abs_change >= self.threshold:
            # 防止重复推送（冷却时间）
            if current_time - self.last_alert_time < self.alert_cooldown:
                print(f"⏳ 警报冷却中，跳过本次推送")
                return
            
            direction = "📈 上涨" if price_change > 0 else "📉 下跌"
            alert_message = f"""
🚨 【价格波动警报】
{status}
⚠️ 警报原因: {direction} {abs_change:.2f}% 超过阈值 {self.threshold}%
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
⏰ 推送时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
            """
            
            NotificationManager.notify_all(alert_message.strip())
            self.last_alert_time = current_time
        else:
            # 正常监控输出
            if ENABLE_CONSOLE:
                print(status.strip())
    
    async def monitor_with_websocket(self):
        """使用WebSocket实时监控（推荐）"""
        config = {
            'enableRateLimit': True,
            'timeout': 30000,
            # 价格监控不需要API密钥，使用公共API即可
            # 'apiKey': API_KEY,
            # 'secret': SECRET,
        }
        
        if USE_PROXY:
            config['proxies'] = PROXY
        
        exchange = ccxtpro.binance(config)
        
        print(f"🚀 开始实时监控 {self.symbol} ({self.timeframe}) 价格波动...")
        print(f"📊 波动阈值: ±{self.threshold}%")
        print(f"⏱️  检查间隔: {CHECK_INTERVAL}秒\n")
        
        last_check_time = 0
        
        try:
            while True:
                try:
                    # 监听实时ticker
                    ticker = await exchange.watch_ticker(self.symbol)
                    current_time = time.time()
                    
                    # 按照设定的时间间隔检查K线数据
                    if current_time - last_check_time >= CHECK_INTERVAL:
                        # 使用同步方式获取K线数据
                        kline_data = self.fetch_latest_kline()
                        self.check_price_change(kline_data)
                        last_check_time = current_time
                    
                except Exception as e:
                    print(f"❌ WebSocket错误: {e}")
                    await asyncio.sleep(5)
                    
        except KeyboardInterrupt:
            print("\n⏹️  监控已停止")
        finally:
            await exchange.close()
    
    def monitor_with_polling(self):
        """使用轮询方式监控"""
        print(f"🚀 开始轮询监控 {self.symbol} ({self.timeframe}) 价格波动...")
        print(f"📊 波动阈值: ±{self.threshold}%")
        print(f"⏱️  检查间隔: {CHECK_INTERVAL}秒\n")
        
        try:
            while True:
                kline_data = self.fetch_latest_kline()
                self.check_price_change(kline_data)
                time.sleep(CHECK_INTERVAL)
        except KeyboardInterrupt:
            print("\n⏹️  监控已停止")


class MultiSymbolMonitor:
    """多币种监控器"""
    
    def __init__(self, timeframe, threshold, min_volume,alert_cooldown):
        self.timeframe = timeframe
        self.threshold = threshold
        self.min_volume = min_volume
        self.exchange = None
        self.last_alert_times = {}  # 记录每个币种的最后警报时间
        self.alert_cooldown = alert_cooldown  # 20分钟冷却
        
    def init_exchange(self):
        """初始化交易所连接"""
        config = {
            'enableRateLimit': True,
            'timeout': 30000,
            'options': {'defaultType': 'future'},  # 设置为合约市场
        }
        
        if USE_PROXY:
            config['proxies'] = PROXY
        
        self.exchange = ccxt.binance(config)
        print(f"✅ 已连接到币安合约市场（公共API模式）")
    
    def get_usdt_futures_symbols(self):
        """获取所有USDT合约交易对"""
        try:
            print("📊 正在获取币安合约市场信息...")
            tickers = self.exchange.fetch_tickers()
            
            # 筛选USDT永续合约且满足成交量要求的交易对
            valid_symbols = []
            for symbol, ticker in tickers.items():
                # 只要USDT永续合约：格式为 BTC/USDT:USDT
                if '/USDT:USDT' in symbol:
                    volume_usdt = ticker.get('quoteVolume', 0) or 0
                    if volume_usdt >= self.min_volume:
                        valid_symbols.append(symbol)
            
            valid_symbols.sort()
            print(f"✅ 找到 {len(valid_symbols)} 个符合条件的USDT永续合约")
            print(f"📈 成交量筛选条件: >= ${self.min_volume:,.0f} USDT\n")
            
            return valid_symbols
        except Exception as e:
            print(f"❌ 获取交易对失败: {e}")
            return []
    
    def check_symbol_price_change(self, symbol):
        """检查单个币种的价格变动"""
        try:
            # 获取最近2根K线
            ohlcv = self.exchange.fetch_ohlcv(symbol, self.timeframe, limit=2)
            
            if len(ohlcv) >= 2:
                prev_close = ohlcv[-2][4]
                current_close = ohlcv[-1][4]
                
                # 计算涨跌幅
                price_change = ((current_close - prev_close) / prev_close) * 100
                abs_change = abs(price_change)
                
                # 检查是否超过阈值
                if abs_change >= self.threshold:
                    current_time = time.time()
                    last_alert = self.last_alert_times.get(symbol, 0)
                    
                    # 冷却期检查
                    if current_time - last_alert >= self.alert_cooldown:
                        direction = "📈 暴涨" if price_change > 0 else "📉 暴跌"
                        
                        alert_message = f"""
🚨 【价格异动警报】
━━━━━━━━━━━━━━━━━━
💰 币种: {symbol}
{direction} {abs_change:.2f}%
━━━━━━━━━━━━━━━━━━
📊 前周期价格: ${prev_close:,.4f}
💵 当前价格: ${current_close:,.4f}
📈 价格变动: {price_change:+.2f}%
⏰ 推送时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
                        """
                        
                        NotificationManager.notify_all(alert_message.strip())
                        self.last_alert_times[symbol] = current_time
                        return True
                        
            return False
        except Exception as e:
            # 静默处理单个币种的错误，避免影响整体监控
            return False
    
    def check_funding_rate(self, symbol):
        """检查资金费率是否异常"""
        if not ENABLE_FUNDING_RATE_MONITOR:
            return False
            
        try:
            # 获取资金费率信息
            funding = self.exchange.fetch_funding_rate(symbol)
            
            if funding and 'fundingRate' in funding:
                funding_rate = funding['fundingRate'] * 100  # 转换为百分比
                abs_rate = abs(funding_rate)
                
                # 检查是否超过阈值
                if abs_rate >= FUNDING_RATE_THRESHOLD:
                    current_time = time.time()
                    alert_key = f"{symbol}_funding"
                    last_alert = self.last_alert_times.get(alert_key, 0)
                    
                    # 冷却期检查
                    if current_time - last_alert >= self.alert_cooldown:
                        # 判断做多还是做空成本高
                        if funding_rate > 0:
                            status = "🔴 做多成本极高"
                            suggestion = "建议: 市场看多情绪过热，可考虑做空"
                        else:
                            status = "🟢 做空成本极高"
                            suggestion = "建议: 市场看空情绪过热，可考虑做多"
                        
                        # 获取下次结算时间
                        next_funding_time = funding.get('fundingTimestamp', 0)
                        if next_funding_time:
                            next_time_str = datetime.fromtimestamp(next_funding_time / 1000).strftime('%Y-%m-%d %H:%M:%S')
                        else:
                            next_time_str = "未知"
                        
                        alert_message = f"""
⚡ 【资金费率异常警报】
━━━━━━━━━━
💰 币种: {symbol}
{status}
📊 当前资金费率: {funding_rate:+.4f}%
━━━━━━━━━━
⏰ 下次结算: {next_time_str}
⏱️ 推送时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
                        """
                        
                        NotificationManager.notify_all(alert_message.strip())
                        self.last_alert_times[alert_key] = current_time
                        return True
                        
            return False
        except Exception as e:
            # 静默处理错误
            return False
    
    def monitor_all_symbols(self):
        """监控所有符合条件的币种"""
        print(f"🚀 开始全市场监控 ({self.timeframe})")
        print(f"📊 价格波动阈值: ±{self.threshold}%")
        if ENABLE_FUNDING_RATE_MONITOR:
            print(f"⚡ 资金费率阈值: ±{FUNDING_RATE_THRESHOLD}%（每5轮检查）")
        print(f"⏱️  检查间隔: {CHECK_INTERVAL}秒")
        print(f"💧 最小成交量: ${self.min_volume:,.0f} USDT\n")
        
        # 获取交易对列表
        symbols = self.get_usdt_futures_symbols()
        
        if not symbols:
            print("❌ 未找到符合条件的交易对")
            return
        print(f"开始监控 {len(symbols)} 个币种:")
        
        try:
            round_count = 0
            while True:
                round_count += 1
                start_time = time.time()
                alert_count = 0
                
                print(f"🔍 第 {round_count} 轮扫描 - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
                
                # 批量检查所有币种
                for i, symbol in enumerate(symbols):
                    # 检查价格变动
                    if self.check_symbol_price_change(symbol):
                        alert_count += 1
                    
                    # 检查资金费率（每5轮检查一次，避免请求过多）
                    if ENABLE_FUNDING_RATE_MONITOR and round_count % 5 == 1:
                        if self.check_funding_rate(symbol):
                            alert_count += 1
                    
                    # 每检查20个币种，稍微延迟一下，避免请求过快
                    if (i + 1) % 20 == 0:
                        time.sleep(0.5)
                
                elapsed = time.time() - start_time
                print(f"✅ 扫描完成，用时 {elapsed:.1f}秒，触发警报 {alert_count} 次\n")
                
                # 等待下次检查
                time.sleep(max(0, CHECK_INTERVAL - elapsed))
                
        except KeyboardInterrupt:
            print("\n⏹️  监控已停止")


# ==================== 主程序 ====================

def main():
    """主函数"""
    print("\n" + "="*60)
    print("🔔 币安合约价格波动监控系统")
    print("="*60 + "\n")
    
    if MONITOR_ALL_SYMBOLS:
        # 全市场监控模式
        monitor = MultiSymbolMonitor(TIMEFRAME, PRICE_CHANGE_THRESHOLD, MIN_VOLUME_USDT,alert_cooldown)
        monitor.init_exchange()
        monitor.monitor_all_symbols()
    else:
        # 单币种监控模式
        monitor = PriceMonitor(SYMBOL, TIMEFRAME, PRICE_CHANGE_THRESHOLD)
        monitor.init_exchange()
        
        # 选择监控模式
        use_websocket = True  # 设置为True使用WebSocket模式（更稳定）
        
        if use_websocket:
            # 使用WebSocket实时监控（推荐）
            try:
                asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
                asyncio.run(monitor.monitor_with_websocket())
            except Exception as e:
                print(f"❌ WebSocket监控失败: {e}")
                print("⚠️  切换到轮询模式...")
                monitor.monitor_with_polling()
        else:
            # 使用轮询模式
            monitor.monitor_with_polling()


if __name__ == "__main__":
    main()
