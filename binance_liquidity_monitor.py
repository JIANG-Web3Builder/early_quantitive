import os
"""
币安合约流动性监控与推送
监控成交额/市值的流动性指标，超过阈值时推送通知
流动性指标 = 24小时成交额(USDT) / 市值

市值数据获取策略（多数据源容错）：
1. 混合计算（推荐）：CoinGecko流通供应量 × 币安实时价格
   - 价格来自币安（实时、准确）
   - 流通量来自CoinGecko（覆盖10000+币种）
   - 自动缓存流通量数据，减少API调用
2. 备用方案：CoinGecko直接市值
3. 备用方案：CoinMarketCap API（需要API Key）
"""

import ccxt
from datetime import datetime
import requests
import json
import time
import pandas as pd

# Binance API 配置
API_KEY = os.getenv("BINANCE_API_KEY", "")
SECRET = os.getenv("BINANCE_API_SECRET", "")

# 代理配置（如果需要）
PROXY = {
    'http': 'http://127.0.0.1:7897',
    'https': 'http://127.0.0.1:7897',
}
USE_PROXY = True  # 是否使用代理

# 监控配置
MONITOR_ALL_SYMBOLS = True  # 是否监控全市场合约币种
SYMBOL = 'BTC/USDT'  # 单币种监控的交易对（当MONITOR_ALL_SYMBOLS=False时使用）

# 流动性指标阈值配置
LIQUIDITY_HIGH_THRESHOLD = 0.3  # 流动性过高阈值（例如 0.5 表示成交额是市值的50%）
LIQUIDITY_LOW_THRESHOLD = 0.0001  # 流动性过低阈值（例如 0.05 表示成交额是市值的5%）
LIQUIDITY_CHANGE_THRESHOLD = 50.0  # 流动性变化率阈值（%），例如50.0表示流动性指标变化50%

CHECK_INTERVAL = 300  # 检查间隔（秒），建议300秒（5分钟）
MIN_VOLUME_USDT = 1000000  # 最小24小时成交量（USDT），过滤低流动性币种
MIN_MARKET_CAP = 10000000  # 最小市值（USDT），过滤小市值币种
ALERT_COOLDOWN = 1200  # 警报冷却时间（秒），例如1200表示20分钟

# 推送配置
ENABLE_WECHAT = False  # 是否启用企业微信推送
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
ENABLE_DEBUG_LOG = True  # 是否启用调试日志（记录跳过的币种和原因）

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
    def notify_all(cls, message, subject="币安流动性监控提醒"):
        """发送所有已启用的通知"""
        cls.send_console(message)
        cls.send_wechat(message)
        cls.send_dingtalk(message)
        cls.send_email(subject, message)
        cls.send_telegram(message)


# ==================== 多数据源市值获取 ====================

class MultiSourceMarketCapAPI:
    """市值计算API - 使用CoinGecko流通量 × 币安实时价格"""
    
    # CoinGecko API配置
    COINGECKO_BASE_URL = "https://api.coingecko.com/api/v3"
    
    # 币安API配置
    BINANCE_BASE_URL = "https://api.binance.com"
    
    # 缓存流通供应量数据（避免频繁请求）
    circulating_supply_cache = {}
    
    # 币种到CoinGecko ID的映射（常见币种 + Meme币）
    SYMBOL_TO_COINGECKO_ID = {
        # 主流币
        'BTC': 'bitcoin', 'ETH': 'ethereum', 'BNB': 'binancecoin',
        'SOL': 'solana', 'XRP': 'ripple', 'ADA': 'cardano',
        'AVAX': 'avalanche-2', 'DOGE': 'dogecoin', 'DOT': 'polkadot',
        'MATIC': 'matic-network', 'LINK': 'chainlink', 'UNI': 'uniswap',
        'ATOM': 'cosmos', 'LTC': 'litecoin', 'BCH': 'bitcoin-cash',
        'NEAR': 'near', 'APT': 'aptos', 'ARB': 'arbitrum',
        'OP': 'optimism', 'AAVE': 'aave', 'FIL': 'filecoin',
        'STX': 'blockstack', 'INJ': 'injective-protocol', 'SUI': 'sui',
        'TIA': 'celestia', 'SEI': 'sei-network', 'IMX': 'immutable-x',
        'RUNE': 'thorchain', 'FTM': 'fantom', 'ALGO': 'algorand',
        'VET': 'vechain', 'ICP': 'internet-computer', 'GRT': 'the-graph',
        'SAND': 'the-sandbox', 'MANA': 'decentraland', 'AXS': 'axie-infinity',
        'THETA': 'theta-token', 'EOS': 'eos', 'XTZ': 'tezos',
        'FLOW': 'flow', 'EGLD': 'elrond-erd-2', 'XLM': 'stellar',
        'HBAR': 'hedera-hashgraph', 'QNT': 'quant-network', 'LDO': 'lido-dao',
        'CRV': 'curve-dao-token', 'MKR': 'maker', 'COMP': 'compound-governance-token',
        'SNX': 'synthetix-network-token', 'SUSHI': 'sushi', 'YFI': 'yearn-finance',
        '1INCH': '1inch', 'ENJ': 'enjincoin', 'BAT': 'basic-attention-token',
        'ZRX': '0x', 'STORJ': 'storj', 'OCEAN': 'ocean-protocol',
        
        # Meme币和新币（注意：币安合约的1000倍币需要特殊处理）
        'PEPE': 'pepe', 'SHIB': 'shiba-inu', 'BONK': 'bonk',
        'FLOKI': 'floki', 'LUNC': 'terra-luna', 'WIF': 'dogwifcoin',
        'BOME': 'book-of-meme', 'MEME': 'memecoin', 'DEGEN': 'degen-base',
        'TURBO': 'turbo', 'NEIRO': 'neiro', 'POPCAT': 'popcat',
        'MEW': 'cat-in-a-dogs-world', 'BRETT': 'brett', 'MOG': 'mog-coin',
        'BABYDOGE': 'baby-doge-coin', 'BANANA': 'banana-gun',
    }
    
    @classmethod
    def get_circulating_supply_from_coingecko(cls, base_symbol):
        """从CoinGecko获取流通供应量"""
        # 检查缓存
        if base_symbol in cls.circulating_supply_cache:
            return cls.circulating_supply_cache[base_symbol]
        
        try:
            # 处理币安合约的1000倍币种（如1000PEPE -> PEPE）
            actual_symbol = base_symbol
            if base_symbol.startswith('1000'):
                actual_symbol = base_symbol[4:]  # 去掉"1000"前缀
            elif base_symbol.startswith('1MB'):
                actual_symbol = base_symbol[3:]  # 处理1MBABYDOGE -> BABYDOGE
            
            # 获取CoinGecko ID
            coin_id = cls.SYMBOL_TO_COINGECKO_ID.get(actual_symbol)
            if not coin_id:
                coin_id = actual_symbol.lower()
            
            url = f"{cls.COINGECKO_BASE_URL}/coins/{coin_id}"
            params = {
                'localization': 'false',
                'tickers': 'false',
                'market_data': 'true',
                'community_data': 'false',
                'developer_data': 'false',
                'sparkline': 'false'
            }
            
            proxies = PROXY if USE_PROXY else None
            response = requests.get(url, params=params, proxies=proxies, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                circulating_supply = data.get('market_data', {}).get('circulating_supply', 0)
                if circulating_supply and circulating_supply > 0:
                    # 缓存结果
                    cls.circulating_supply_cache[base_symbol] = circulating_supply
                    if ENABLE_DEBUG_LOG:
                        print(f"✅ {base_symbol}: 获取流通量成功 ({circulating_supply:,.0f})")
                    return circulating_supply
            
            if ENABLE_DEBUG_LOG:
                print(f"❌ {base_symbol}: CoinGecko未找到数据 (ID: {coin_id}, Status: {response.status_code})")
            return None
        except Exception as e:
            if ENABLE_DEBUG_LOG:
                print(f"❌ {base_symbol}: CoinGecko请求异常 - {e}")
            return None
    
    @classmethod
    def get_price_from_binance(cls, base_symbol):
        """从币安获取实时价格（USDT计价）"""
        try:
            # 处理币安合约的1000倍币种（如1000PEPE -> PEPE）
            actual_symbol = base_symbol
            if base_symbol.startswith('1000'):
                actual_symbol = base_symbol[4:]  # 去掉"1000"前缀
            elif base_symbol.startswith('1MB'):
                actual_symbol = base_symbol[3:]  # 处理1MBABYDOGE -> BABYDOGE
            
            symbol_spot = f"{actual_symbol}USDT"
            url = f"{cls.BINANCE_BASE_URL}/api/v3/ticker/price"
            params = {'symbol': symbol_spot}
            
            proxies = PROXY if USE_PROXY else None
            response = requests.get(url, params=params, proxies=proxies, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                price = float(data.get('price', 0))
                if price > 0:
                    return price
            
            if ENABLE_DEBUG_LOG:
                print(f"❌ {base_symbol}: 币安价格获取失败")
            return None
        except Exception as e:
            if ENABLE_DEBUG_LOG:
                print(f"❌ {base_symbol}: 币安请求异常 - {e}")
            return None
    
    @classmethod
    def calculate_market_cap_hybrid(cls, base_symbol):
        """
        混合计算市值：
        流通供应量（CoinGecko） × 实时价格（币安） = 市值
        """
        # 1. 从CoinGecko获取流通供应量
        circulating_supply = cls.get_circulating_supply_from_coingecko(base_symbol)
        if not circulating_supply:
            return None
        
        # 2. 从币安获取实时价格
        price = cls.get_price_from_binance(base_symbol)
        if not price:
            return None
        
        # 3. 计算市值
        market_cap = circulating_supply * price
        
        if ENABLE_DEBUG_LOG:
            print(f"💰 {base_symbol}: 市值 = {circulating_supply:,.0f} × ${price:.6f} = ${market_cap:,.0f}")
        
        return market_cap
    
    @classmethod
    def get_market_cap(cls, base_symbol):
        """
        获取市值：CoinGecko流通供应量 × 币安实时价格
        这是唯一的计算方法，确保数据准确性
        """
        return cls.calculate_market_cap_hybrid(base_symbol)


# ==================== 流动性监控器 ====================

class LiquidityMonitor:
    """流动性监控器"""
    
    def __init__(self):
        self.exchange = None
        self.last_alert_times = {}  # 记录每个币种的最后警报时间
        self.last_liquidity_values = {}  # 记录每个币种的上一次流动性值
        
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
                    if volume_usdt >= MIN_VOLUME_USDT:
                        valid_symbols.append(symbol)
            
            valid_symbols.sort()
            print(f"✅ 找到 {len(valid_symbols)} 个符合条件的USDT永续合约")
            print(f"📈 成交量筛选条件: >= ${MIN_VOLUME_USDT:,.0f} USDT\n")
            
            return valid_symbols
        except Exception as e:
            print(f"❌ 获取交易对失败: {e}")
            return []
    
    def calculate_liquidity_ratio(self, symbol):
        """
        计算流动性比率 = 24小时成交额 / 市值
        返回: (流动性比率, 成交额, 市值, 价格) 或 None
        """
        try:
            # 1. 获取24小时成交数据
            ticker = self.exchange.fetch_ticker(symbol)
            volume_usdt = ticker.get('quoteVolume', 0) or 0  # 24小时成交额(USDT)
            price = ticker.get('last', 0) or 0  # 当前价格
            base_symbol = symbol.split('/')[0]
            
            if volume_usdt < MIN_VOLUME_USDT:
                if ENABLE_DEBUG_LOG:
                    print(f"⏭️  跳过 {base_symbol}: 成交量过低 (${volume_usdt:,.0f} < ${MIN_VOLUME_USDT:,.0f})")
                return None
            
            # 2. 获取市值（多数据源）
            market_cap = MultiSourceMarketCapAPI.get_market_cap(base_symbol)
            
            if not market_cap:
                if ENABLE_DEBUG_LOG:
                    print(f"⚠️  跳过 {base_symbol}: 无法获取市值数据 (成交额: ${volume_usdt:,.0f})")
                return None
            
            if market_cap < MIN_MARKET_CAP:
                if ENABLE_DEBUG_LOG:
                    print(f"⏭️  跳过 {base_symbol}: 市值过低 (${market_cap:,.0f} < ${MIN_MARKET_CAP:,.0f})")
                return None
            
            # 3. 计算流动性比率
            liquidity_ratio = volume_usdt / market_cap
            
            return {
                'liquidity_ratio': liquidity_ratio,
                'volume_usdt': volume_usdt,
                'market_cap': market_cap,
                'price': price
            }
            
        except Exception as e:
            # 静默处理错误
            return None
    
    def check_liquidity_alert(self, symbol, data):
        """
        检查流动性指标是否触发警报
        警报类型：
        1. 流动性过高（异常活跃）
        2. 流动性过低（流动性枯竭）
        3. 流动性急剧变化
        """
        if not data:
            return
        
        liquidity_ratio = data['liquidity_ratio']
        volume_usdt = data['volume_usdt']
        market_cap = data['market_cap']
        price = data['price']
        
        current_time = time.time()
        last_alert = self.last_alert_times.get(symbol, 0)
        
        # 检查冷却期
        if current_time - last_alert < ALERT_COOLDOWN:
            return
        
        alert_triggered = False
        alert_type = ""
        alert_message = ""
        
        # 类型1: 流动性过高
        if liquidity_ratio >= LIQUIDITY_HIGH_THRESHOLD:
            alert_triggered = True
            alert_type = "🔥 流动性异常活跃"
            alert_message = f"""
🚨 【流动性异常警报 - 过度活跃】
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
💰 币种: {symbol}
{alert_type}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📊 流动性比率: {liquidity_ratio*100:.2f}%
💵 当前价格: ${price:,.4f}
💰 24H成交额: ${volume_usdt:,.0f}
🏦 市值: ${market_cap:,.0f}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
⚠️ 说明: 成交额占市值的 {liquidity_ratio*100:.2f}%，市场异常活跃！
可能原因: 重大利好/利空消息、巨鲸操作、市场情绪高涨
建议: 关注价格波动，谨慎追涨杀跌
⏰ 推送时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
            """
        
        # 类型2: 流动性过低
        elif liquidity_ratio <= LIQUIDITY_LOW_THRESHOLD:
            alert_triggered = True
            alert_type = "❄️ 流动性枯竭"
            alert_message = f"""
🚨 【流动性异常警报 - 流动性不足】
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
💰 币种: {symbol}
{alert_type}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📊 流动性比率: {liquidity_ratio*100:.2f}%
💵 当前价格: ${price:,.4f}
💰 24H成交额: ${volume_usdt:,.0f}
🏦 市值: ${market_cap:,.0f}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
⚠️ 说明: 成交额仅占市值的 {liquidity_ratio*100:.2f}%，流动性严重不足！
可能原因: 市场关注度下降、项目发展停滞、投资者信心不足
建议: 谨慎交易，注意滑点风险
⏰ 推送时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
            """
        
        # 类型3: 流动性急剧变化
        if symbol in self.last_liquidity_values:
            last_ratio = self.last_liquidity_values[symbol]
            ratio_change = ((liquidity_ratio - last_ratio) / last_ratio) * 100
            
            if abs(ratio_change) >= LIQUIDITY_CHANGE_THRESHOLD:
                alert_triggered = True
                direction = "📈 激增" if ratio_change > 0 else "📉 骤降"
                alert_type = f"⚡ 流动性{direction}"
                alert_message = f"""
🚨 【流动性异常警报 - 急剧变化】
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
💰 币种: {symbol}
{alert_type} {abs(ratio_change):.1f}%
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📊 当前流动性比率: {liquidity_ratio*100:.2f}%
📈 上次流动性比率: {last_ratio*100:.2f}%
📉 变化幅度: {ratio_change:+.1f}%
💵 当前价格: ${price:,.4f}
💰 24H成交额: ${volume_usdt:,.0f}
🏦 市值: ${market_cap:,.0f}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
⚠️ 说明: 流动性在短时间内{direction} {abs(ratio_change):.1f}%！
建议: 密切关注市场动态和价格变化
⏰ 推送时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
                """
        
        # 保存当前流动性值
        self.last_liquidity_values[symbol] = liquidity_ratio
        
        # 发送警报
        if alert_triggered:
            NotificationManager.notify_all(alert_message.strip())
            self.last_alert_times[symbol] = current_time
            return True
        
        return False
    
    def monitor_single_symbol(self, symbol):
        """监控单个币种"""
        print(f"🚀 开始监控 {symbol} 流动性指标...")
        print(f"📊 流动性过高阈值: {LIQUIDITY_HIGH_THRESHOLD*100:.1f}%")
        print(f"📊 流动性过低阈值: {LIQUIDITY_LOW_THRESHOLD*100:.1f}%")
        print(f"📊 流动性变化阈值: ±{LIQUIDITY_CHANGE_THRESHOLD:.1f}%")
        print(f"⏱️  检查间隔: {CHECK_INTERVAL}秒\n")
        
        try:
            round_count = 0
            while True:
                round_count += 1
                print(f"🔍 第 {round_count} 轮检查 - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
                
                # 计算流动性指标
                data = self.calculate_liquidity_ratio(symbol)
                
                if data:
                    liquidity_ratio = data['liquidity_ratio']
                    volume_usdt = data['volume_usdt']
                    market_cap = data['market_cap']
                    price = data['price']
                    
                    # 检查是否触发警报
                    alert_triggered = self.check_liquidity_alert(symbol, data)
                    
                    # 显示当前状态
                    status = f"""
📊 {symbol} 流动性监控
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📈 流动性比率: {liquidity_ratio*100:.2f}%
💵 当前价格: ${price:,.4f}
💰 24H成交额: ${volume_usdt:,.0f}
🏦 市值: ${market_cap:,.0f}
🎯 阈值: 过高>{LIQUIDITY_HIGH_THRESHOLD*100:.1f}% | 过低<{LIQUIDITY_LOW_THRESHOLD*100:.1f}%
                    """
                    if ENABLE_CONSOLE and not alert_triggered:
                        print(status.strip())
                else:
                    print(f"⚠️ 无法获取 {symbol} 的流动性数据")
                
                print(f"⏳ 等待 {CHECK_INTERVAL} 秒后进行下一轮检查...\n")
                time.sleep(CHECK_INTERVAL)
                
        except KeyboardInterrupt:
            print("\n⏹️  监控已停止")
    
    def monitor_all_symbols(self):
        """监控所有符合条件的币种"""
        print(f"🚀 开始全市场流动性监控")
        print(f"📊 流动性过高阈值: {LIQUIDITY_HIGH_THRESHOLD*100:.1f}%")
        print(f"📊 流动性过低阈值: {LIQUIDITY_LOW_THRESHOLD*100:.1f}%")
        print(f"📊 流动性变化阈值: ±{LIQUIDITY_CHANGE_THRESHOLD:.1f}%")
        print(f"⏱️  检查间隔: {CHECK_INTERVAL}秒")
        print(f"💧 最小成交量: ${MIN_VOLUME_USDT:,.0f} USDT")
        print(f"🏦 最小市值: ${MIN_MARKET_CAP:,.0f} USDT\n")
        
        # 获取交易对列表
        symbols = self.get_usdt_futures_symbols()
        
        if not symbols:
            print("❌ 未找到符合条件的交易对")
            return
        
        # 使用所有符合条件的币种（通过多数据源获取市值）
        valid_symbols = symbols
        
        print(f"✅ 找到 {len(valid_symbols)} 个可监控的币种（多数据源获取市值: CoinGecko优先）")
        print(f"📋 监控币种列表: {', '.join([s.split('/')[0] for s in valid_symbols[:20]])}{'...' if len(valid_symbols) > 20 else ''}\n")
        
        try:
            round_count = 0
            while True:
                round_count += 1
                start_time = time.time()
                alert_count = 0
                success_count = 0
                
                print(f"🔍 第 {round_count} 轮扫描 - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
                
                # 批量检查所有币种
                for i, symbol in enumerate(valid_symbols):
                    data = self.calculate_liquidity_ratio(symbol)
                    
                    if data:
                        success_count += 1
                        if self.check_liquidity_alert(symbol, data):
                            alert_count += 1
                    
                    # 每检查5个币种，稍微延迟一下，避免请求过快
                    # CoinGecko免费API有速率限制：50次/分钟
                    if (i + 1) % 5 == 0:
                        time.sleep(1.5)
                
                elapsed = time.time() - start_time
                print(f"✅ 扫描完成，用时 {elapsed:.1f}秒")
                print(f"📊 成功检查 {success_count}/{len(valid_symbols)} 个币种")
                print(f"🚨 触发警报 {alert_count} 次\n")
                
                # 等待下次检查
                wait_time = max(0, CHECK_INTERVAL - elapsed)
                if wait_time > 0:
                    print(f"⏳ 等待 {wait_time:.0f} 秒后进行下一轮扫描...\n")
                    time.sleep(wait_time)
                
        except KeyboardInterrupt:
            print("\n⏹️  监控已停止")


# ==================== 主程序 ====================

def main():
    """主函数"""
    print("\n" + "="*60)
    print("💧 币安合约流动性监控系统")
    print("📊 监控指标: 24小时成交额 / 市值")
    print("="*60 + "\n")
    
    monitor = LiquidityMonitor()
    monitor.init_exchange()
    
    if MONITOR_ALL_SYMBOLS:
        # 全市场监控模式
        monitor.monitor_all_symbols()
    else:
        # 单币种监控模式
        monitor.monitor_single_symbol(SYMBOL)


if __name__ == "__main__":
    main()
