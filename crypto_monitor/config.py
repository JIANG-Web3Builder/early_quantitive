# -*- coding: utf-8 -*-
import os
"""
MYX合约监控配置文件
"""

# ==================== 监控配置 ====================
# 监控的交易对（币安合约格式）
SYMBOL = "MYXUSDT"  # 交易对名称
SYMBOL_LOWER = "myxusdt"  # WebSocket订阅用小写

# 价格波动监控配置
PRICE_CHANGE_THRESHOLD = 8.0  # 5分钟内价格波动阈值（%）
PRICE_WINDOW_MINUTES = 5  # 价格监控时间窗口（分钟）

# 资金费率监控配置
FUNDING_RATE_THRESHOLD = 0.001  # 资金费率阈值
FUNDING_RATE_NEGATIVE_THRESHOLD = -0.001  # 负资金费率阈值

# 警报冷却时间（秒），避免频繁推送
ALERT_COOLDOWN = 300  # 5分钟

# ==================== 代理配置 ====================
PROXY = {
    'http': 'http://127.0.0.1:7897',
    'https': 'http://127.0.0.1:7897',
}
USE_PROXY = True  # 是否使用代理

# ==================== 企业微信配置 ====================
ENABLE_WECHAT = True  # 是否启用企业微信推送
WECHAT_WEBHOOK = os.getenv("WECHAT_WEBHOOK", "")
# 如需更换，请修改上方的key值

# ==================== 控制台输出配置 ====================
ENABLE_CONSOLE = True  # 是否启用控制台输出
ENABLE_DEBUG = True  # 是否启用调试日志

# ==================== WebSocket配置 ====================
# 币安合约WebSocket地址
BINANCE_WS_URL = "wss://fstream.binance.com/ws"
BINANCE_API_URL = "https://fapi.binance.com"

# 重连配置
WS_RECONNECT_DELAY = 5  # WebSocket断开后重连延迟（秒）
WS_PING_INTERVAL = 30  # WebSocket心跳间隔（秒）
