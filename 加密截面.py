import os
"""
加密货币截面因子多空策略 v2.0
调仓周期：12小时
策略：做多前3名，做空后3名
改进：
1. 修复了 exchange 未初始化的问题
2. 使用更有效的量化因子
3. 增加风险控制和仓位管理
4. 优化代码结构和错误处理
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import time
import warnings
from typing import Dict, List, Optional, Tuple
warnings.filterwarnings('ignore')

from binance.client import Client
from binance.exceptions import BinanceAPIException

class CryptoFactorStrategy:
    def __init__(self, api_key: str, api_secret: str, trade_amount_usdt: float = 1000):
        """
        初始化策略
        :param api_key: 币安API Key
        :param api_secret: 币安API Secret
        :param trade_amount_usdt: 每个币种的交易金额（USDT）
        """
        self.client = Client(api_key, api_secret)
        self.trade_amount_usdt = trade_amount_usdt
        self.current_positions = {}
        self.leverage = 10  # 降低杠杆以控制风险
        self.max_position_size = 6  # 最多持有6个仓位（3多3空）
        
    def get_tradable_symbols(self, min_volume_24h: float = 5000000) -> List[str]:
        """
        获取可交易的币种列表（过滤低流动性币种）
        :param min_volume_24h: 最小24小时成交量（USDT）
        :return: 符合条件的交易对列表
        """
        try:
            # 获取所有USDT永续合约
            exchange_info = self.client.futures_exchange_info()
            tickers = self.client.futures_ticker()
            
            # 转换为字典方便查询
            ticker_dict = {t['symbol']: t for t in tickers}
            
            symbols = []
            for symbol_info in exchange_info['symbols']:
                symbol = symbol_info['symbol']
                
                # 只选择USDT永续合约且状态为TRADING
                if (symbol.endswith('USDT') and 
                    symbol_info['status'] == 'TRADING' and
                    symbol_info['contractType'] == 'PERPETUAL'):
                    
                    if symbol in ticker_dict:
                        # 过滤成交量
                        volume = float(ticker_dict[symbol].get('quoteVolume', 0))
                        if volume > min_volume_24h:
                            symbols.append(symbol)
            
            # 按成交量排序，取前50个
            symbols_with_volume = [(s, float(ticker_dict[s]['quoteVolume'])) for s in symbols]
            symbols_with_volume.sort(key=lambda x: x[1], reverse=True)
            
            top_symbols = [s[0] for s in symbols_with_volume[:50]]
            print(f"✓ 找到 {len(top_symbols)} 个高流动性交易对")
            
            return top_symbols
            
        except Exception as e:
            print(f"✗ 获取交易对列表失败: {e}")
            return []
    
    def fetch_ohlcv_data(self, symbol: str, interval: str = '1h', limit: int = 720) -> Optional[pd.DataFrame]:
        """
        获取K线数据
        :param symbol: 交易对
        :param interval: 时间周期（1m, 5m, 15m, 1h, 4h, 1d等）
        :param limit: 数据条数
        :return: DataFrame或None
        """
        try:
            klines = self.client.futures_klines(
                symbol=symbol,
                interval=interval,
                limit=limit
            )
            
            df = pd.DataFrame(klines, columns=[
                'timestamp', 'open', 'high', 'low', 'close', 'volume',
                'close_time', 'quote_volume', 'trades', 'taker_buy_base',
                'taker_buy_quote', 'ignore'
            ])
            
            # 转换数据类型
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
            for col in ['open', 'high', 'low', 'close', 'volume', 'quote_volume']:
                df[col] = df[col].astype(float)
            
            df = df[['timestamp', 'open', 'high', 'low', 'close', 'volume', 'quote_volume']]
            return df
            
        except Exception as e:
            print(f"  获取{symbol}数据失败: {e}")
            return None
    
    def calculate_enhanced_momentum(self, df: pd.DataFrame) -> Optional[float]:
        """
        增强动量因子：结合趋势强度和持续性
        采用多时间框架动量 + RSI调整
        """
        if len(df) < 168:
            return None
        
        try:
            # 多时间框架收益率
            ret_12h = (df['close'].iloc[-1] / df['close'].iloc[-12] - 1) * 100
            ret_24h = (df['close'].iloc[-1] / df['close'].iloc[-24] - 1) * 100
            ret_3d = (df['close'].iloc[-1] / df['close'].iloc[-72] - 1) * 100
            ret_7d = (df['close'].iloc[-1] / df['close'].iloc[-168] - 1) * 100
            
            # 计算RSI（14周期）
            delta = df['close'].diff()
            gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
            rs = gain / loss
            rsi = 100 - (100 / (1 + rs))
            current_rsi = rsi.iloc[-1]
            
            # RSI调整因子（避免追高杀跌）
            if current_rsi > 70:
                rsi_adjustment = 0.7  # 超买打折
            elif current_rsi < 30:
                rsi_adjustment = 1.3  # 超卖加权
            else:
                rsi_adjustment = 1.0
            
            # 综合动量得分（短期权重更高）
            momentum_score = (
                0.35 * ret_12h +
                0.30 * ret_24h +
                0.20 * ret_3d +
                0.15 * ret_7d
            ) * rsi_adjustment
            
            return momentum_score
            
        except Exception as e:
            return None
    
    def calculate_volume_price_correlation(self, df: pd.DataFrame) -> Optional[float]:
        """
        量价相关性因子：成交量与价格变化的相关性
        正相关表示趋势强劲
        """
        if len(df) < 72:
            return None
        
        try:
            # 计算价格变化率和成交量变化率
            df['price_change'] = df['close'].pct_change()
            df['volume_change'] = df['volume'].pct_change()
            
            # 计算72小时（3天）的相关系数
            correlation = df['price_change'].iloc[-72:].corr(
                df['volume_change'].iloc[-72:]
            )
            
            # 标准化到-100到100
            correlation_score = correlation * 100 if not np.isnan(correlation) else 0
            
            return correlation_score
            
        except Exception as e:
            return None
    
    def calculate_volatility_adjusted_return(self, df: pd.DataFrame) -> Optional[float]:
        """
        波动率调整收益：Sharpe比率的变体
        高收益低波动的币种得分更高
        """
        if len(df) < 168:
            return None
        
        try:
            # 计算对数收益率
            df['returns'] = np.log(df['close'] / df['close'].shift(1))
            
            # 计算过去7天的均值和标准差
            returns_7d = df['returns'].iloc[-168:]
            mean_return = returns_7d.mean()
            std_return = returns_7d.std()
            
            # 避免除零
            if std_return == 0 or np.isnan(std_return):
                return 0
            
            # Sharpe ratio (年化)
            sharpe = (mean_return / std_return) * np.sqrt(24 * 365)
            
            # 标准化得分
            sharpe_score = sharpe * 10
            
            return sharpe_score
            
        except Exception as e:
            return None
    
    def calculate_liquidity_score(self, df: pd.DataFrame) -> Optional[float]:
        """
        流动性得分：基于买卖价差和深度
        使用Amihud非流动性指标的简化版本
        """
        if len(df) < 24:
            return None
        
        try:
            # 计算每小时的价格影响（价格变化/成交量）
            df['price_impact'] = abs(df['close'].pct_change()) / (df['quote_volume'] + 1e-10)
            
            # 平均价格影响（越小越好）
            avg_impact = df['price_impact'].iloc[-24:].mean()
            
            # 转换为得分（对数变换 + 反转）
            liquidity_score = -np.log(avg_impact + 1e-10) * 10
            
            return liquidity_score
            
        except Exception as e:
            return None
    
    def calculate_reversal_indicator(self, df: pd.DataFrame) -> Optional[float]:
        """
        反转指标：捕捉短期过度反应后的反转机会
        """
        if len(df) < 48:
            return None
        
        try:
            # 计算24小时和48小时收益率
            ret_24h = (df['close'].iloc[-1] / df['close'].iloc[-24] - 1) * 100
            ret_48h = (df['close'].iloc[-1] / df['close'].iloc[-48] - 1) * 100
            
            # 如果48小时跌幅很大但24小时开始反弹，给予正分
            # 如果48小时涨幅很大但24小时开始回调，给予负分
            if ret_48h < -10 and ret_24h > 0:
                reversal_score = abs(ret_48h) * 0.3  # 超跌反弹机会
            elif ret_48h > 15 and ret_24h < 0:
                reversal_score = ret_48h * -0.2  # 超涨回调风险
            else:
                reversal_score = 0
            
            return reversal_score
            
        except Exception as e:
            return None
    
    def calculate_funding_rate_factor(self, symbol: str) -> Optional[float]:
        """
        资金费率因子：负资金费率意味着空头支付多头，可能是做多机会
        """
        try:
            # 获取当前资金费率
            funding_info = self.client.futures_funding_rate(symbol=symbol, limit=8)
            
            if not funding_info:
                return 0
            
            # 最近8期资金费率的平均值
            rates = [float(f['fundingRate']) for f in funding_info]
            avg_funding_rate = np.mean(rates) * 100 * 365 * 3  # 年化
            
            # 负资金费率得正分（做多有利），正资金费率得负分
            funding_score = -avg_funding_rate * 50
            
            return funding_score
            
        except Exception as e:
            return 0
    
    def calculate_composite_factor(self, symbol: str) -> Optional[Dict]:
        """
        计算综合因子得分
        """
        df = self.fetch_ohlcv_data(symbol, interval='1h', limit=720)
        if df is None or len(df) < 168:
            return None
        
        try:
            # 计算各个因子
            momentum = self.calculate_enhanced_momentum(df)
            vol_price_corr = self.calculate_volume_price_correlation(df)
            vol_adj_return = self.calculate_volatility_adjusted_return(df)
            liquidity = self.calculate_liquidity_score(df)
            reversal = self.calculate_reversal_indicator(df)
            funding = self.calculate_funding_rate_factor(symbol)
            
            # 检查是否有None值
            factors = [momentum, vol_price_corr, vol_adj_return, liquidity, reversal, funding]
            if any(f is None for f in factors):
                return None
            
            # 因子标准化后加权（可根据回测结果调整权重）
            composite_score = (
                0.35 * momentum +           # 动量最重要
                0.20 * vol_price_corr +     # 量价配合
                0.20 * vol_adj_return +     # 风险调整收益
                0.10 * liquidity +          # 流动性
                0.10 * reversal +           # 反转机会
                0.05 * funding              # 资金费率
            )
            
            return {
                'symbol': symbol,
                'composite_score': composite_score,
                'momentum': momentum,
                'vol_price_corr': vol_price_corr,
                'vol_adj_return': vol_adj_return,
                'liquidity': liquidity,
                'reversal': reversal,
                'funding': funding,
                'last_price': df['close'].iloc[-1]
            }
            
        except Exception as e:
            print(f"  计算{symbol}因子失败: {e}")
            return None
    
    def rank_symbols(self) -> pd.DataFrame:
        """
        对所有币种进行因子排名
        """
        symbols = self.get_tradable_symbols()
        print(f"\n正在分析 {len(symbols)} 个币种的因子...")
        
        results = []
        for i, symbol in enumerate(symbols):
            try:
                factor_data = self.calculate_composite_factor(symbol)
                if factor_data:
                    results.append(factor_data)
                    if (i + 1) % 10 == 0:
                        print(f"  进度: {i+1}/{len(symbols)}")
                
                time.sleep(0.05)  # 避免API限流
                
            except Exception as e:
                print(f"  分析{symbol}失败: {e}")
                continue
        
        if not results:
            print("✗ 没有获取到任何有效数据")
            return pd.DataFrame()
        
        # 按综合得分排序
        df_results = pd.DataFrame(results)
        df_results = df_results.sort_values('composite_score', ascending=False)
        
        print(f"✓ 成功分析 {len(df_results)} 个币种")
        return df_results
    
    def get_target_positions(self, ranked_df: pd.DataFrame) -> Dict[str, str]:
        """
        确定目标持仓（做多前3，做空后3）
        """
        if len(ranked_df) < 6:
            print("✗ 可用币种不足，无法构建投资组合")
            return {}
        
        target_positions = {}
        
        # 做多前3（得分最高）
        long_symbols = ranked_df.head(3)['symbol'].tolist()
        for symbol in long_symbols:
            target_positions[symbol] = 'LONG'
        
        # 做空后3（得分最低）
        short_symbols = ranked_df.tail(3)['symbol'].tolist()
        for symbol in short_symbols:
            target_positions[symbol] = 'SHORT'
        
        return target_positions
    
    def open_position(self, symbol: str, position_side: str):
        """
        开仓
        """
        try:
            # 设置双向持仓模式（如果还没设置）
            try:
                self.client.futures_change_position_mode(dualSidePosition=True)
            except:
                pass  # 可能已经设置过了
            
            # 设置杠杆
            self.client.futures_change_leverage(symbol=symbol, leverage=self.leverage)
            
            # 获取最新价格
            ticker = self.client.futures_symbol_ticker(symbol=symbol)
            current_price = float(ticker["price"])
            
            # 获取交易精度
            exchange_info = self.client.futures_exchange_info()
            symbol_info = next((s for s in exchange_info['symbols'] if s['symbol'] == symbol), None)
            
            if not symbol_info:
                print(f"  ✗ 无法获取{symbol}交易信息")
                return
            
            # 获取数量精度
            quantity_precision = symbol_info['quantityPrecision']
            
            # 计算下单数量
            quantity = self.trade_amount_usdt * self.leverage / current_price
            quantity = round(quantity, quantity_precision)
            
            # 确定订单方向
            side = "BUY" if position_side == "LONG" else "SELL"
            
            # 下单
            order = self.client.futures_create_order(
                symbol=symbol,
                side=side,
                type="MARKET",
                quantity=quantity,
                positionSide=position_side
            )
            
            print(f"  ✓ {'做多' if position_side == 'LONG' else '做空'} {symbol}: {quantity} @ ${current_price:.4f}")
            
        except BinanceAPIException as e:
            print(f"  ✗ 开仓失败 {symbol}: {e.message}")
        except Exception as e:
            print(f"  ✗ 开仓失败 {symbol}: {e}")
    
    def close_position(self, symbol: str):
        """
        平仓（平掉该symbol的所有持仓）
        """
        try:
            # 获取当前持仓
            positions = self.client.futures_position_information(symbol=symbol)
            
            for pos in positions:
                position_amt = float(pos['positionAmt'])
                
                if position_amt != 0:
                    side = "SELL" if position_amt > 0 else "BUY"
                    position_side = "LONG" if position_amt > 0 else "SHORT"
                    
                    order = self.client.futures_create_order(
                        symbol=symbol,
                        side=side,
                        type="MARKET",
                        quantity=abs(position_amt),
                        positionSide=position_side
                    )
                    
                    print(f"  ✓ 平仓 {symbol} ({position_side}): {position_amt}")
                    
        except BinanceAPIException as e:
            print(f"  ✗ 平仓失败 {symbol}: {e.message}")
        except Exception as e:
            print(f"  ✗ 平仓失败 {symbol}: {e}")
    
    def execute_rebalance(self, target_positions: Dict[str, str]):
        """
        执行调仓
        """
        print("\n" + "="*60)
        print(f"⚡ 开始调仓 - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("="*60)
        
        # 平掉不在目标持仓中的仓位
        positions_to_close = []
        for symbol, position_type in list(self.current_positions.items()):
            if symbol not in target_positions or target_positions[symbol] != position_type:
                positions_to_close.append((symbol, position_type))
        
        if positions_to_close:
            print("\n📤 平仓操作:")
            for symbol, position_type in positions_to_close:
                self.close_position(symbol)
                del self.current_positions[symbol]
                time.sleep(0.2)
        
        # 开新仓位
        positions_to_open = []
        for symbol, position_type in target_positions.items():
            if symbol not in self.current_positions:
                positions_to_open.append((symbol, position_type))
        
        if positions_to_open:
            print("\n📥 开仓操作:")
            for symbol, position_type in positions_to_open:
                self.open_position(symbol, position_type)
                self.current_positions[symbol] = position_type
                time.sleep(0.2)
        
        # 显示当前持仓
        print("\n📊 当前持仓:")
        if self.current_positions:
            for symbol, position_type in sorted(self.current_positions.items()):
                emoji = "📈" if position_type == "LONG" else "📉"
                print(f"  {emoji} {symbol}: {position_type}")
        else:
            print("  (空仓)")
        
        print("="*60 + "\n")
    
    def run_backtest(self, days_back: int = 30, rebalance_hours: int = 12):
        """
        完整回测：模拟历史交易并计算收益
        :param days_back: 回测天数
        :param rebalance_hours: 调仓周期（小时）
        """
        print("\n" + "="*60)
        print("📊 历史回测模式")
        print(f"⏰ 回测周期: {days_back}天")
        print(f"🔄 调仓频率: 每{rebalance_hours}小时")
        print("="*60)
        
        # 计算回测的调仓次数
        num_rebalances = (days_back * 24) // rebalance_hours
        
        # 获取可交易币种
        symbols = self.get_tradable_symbols()
        if len(symbols) < 6:
            print("✗ 可交易币种不足")
            return None
        
        # 限制币种数量以提高速度
        symbols = symbols[:30]
        print(f"使用{len(symbols)}个币种进行回测")
        
        # 获取所有币种的历史数据
        print("\n正在获取历史数据...")
        all_data = {}
        for symbol in symbols:
            df = self.fetch_ohlcv_data(symbol, interval='1h', limit=days_back * 24 + 720)
            if df is not None and len(df) > 720:
                all_data[symbol] = df
                print(f"  ✓ {symbol}: {len(df)}条数据")
            time.sleep(0.05)
        
        if len(all_data) < 6:
            print("✗ 有效数据不足")
            return None
        
        print(f"\n✓ 成功获取{len(all_data)}个币种的数据")
        
        # 初始化回测参数
        initial_capital = self.trade_amount_usdt * 6  # 6个仓位的总资金
        portfolio_value = initial_capital
        positions = {}  # {symbol: {'type': 'LONG/SHORT', 'entry_price': price, 'quantity': qty}}
        equity_curve = []
        trade_log = []
        
        # 开始回测
        print("\n开始回测模拟...")
        print("="*60)
        
        for rebalance_idx in range(num_rebalances):
            # 计算当前回测时间点
            lookback_hours = (num_rebalances - rebalance_idx) * rebalance_hours
            current_time_idx = -lookback_hours
            
            if abs(current_time_idx) > days_back * 24:
                continue
            
            print(f"\n📅 调仓 #{rebalance_idx + 1} (T-{lookback_hours}小时)")
            
            # 计算每个币种的因子得分
            factor_scores = []
            for symbol, df in all_data.items():
                if len(df) + current_time_idx < 720:
                    continue
                
                # 使用截至当前时间点的数据
                df_slice = df.iloc[:current_time_idx] if current_time_idx < 0 else df
                
                if len(df_slice) < 168:
                    continue
                
                # 计算因子
                momentum = self.calculate_enhanced_momentum(df_slice)
                vol_price_corr = self.calculate_volume_price_correlation(df_slice)
                vol_adj_return = self.calculate_volatility_adjusted_return(df_slice)
                liquidity = self.calculate_liquidity_score(df_slice)
                reversal = self.calculate_reversal_indicator(df_slice)
                
                if None in [momentum, vol_price_corr, vol_adj_return, liquidity, reversal]:
                    continue
                
                composite_score = (
                    0.35 * momentum +
                    0.20 * vol_price_corr +
                    0.20 * vol_adj_return +
                    0.10 * liquidity +
                    0.15 * reversal
                )
                
                factor_scores.append({
                    'symbol': symbol,
                    'score': composite_score,
                    'price': df_slice['close'].iloc[-1]
                })
            
            if len(factor_scores) < 6:
                print(f"  ⚠️  可用币种不足({len(factor_scores)}个)，跳过")
                continue
            
            # 排序并选择做多做空标的
            factor_scores.sort(key=lambda x: x['score'], reverse=True)
            
            target_long = factor_scores[:3]
            target_short = factor_scores[-3:]
            
            # 平掉旧仓位
            closed_positions = []
            for symbol in list(positions.keys()):
                # 检查是否还在目标持仓中
                should_keep = False
                for target in target_long:
                    if target['symbol'] == symbol and positions[symbol]['type'] == 'LONG':
                        should_keep = True
                        break
                for target in target_short:
                    if target['symbol'] == symbol and positions[symbol]['type'] == 'SHORT':
                        should_keep = True
                        break
                
                if not should_keep:
                    # 平仓
                    pos = positions[symbol]
                    current_price = all_data[symbol].iloc[current_time_idx]['close']
                    
                    if pos['type'] == 'LONG':
                        pnl = (current_price - pos['entry_price']) / pos['entry_price'] * pos['quantity'] * self.leverage
                    else:  # SHORT
                        pnl = (pos['entry_price'] - current_price) / pos['entry_price'] * pos['quantity'] * self.leverage
                    
                    portfolio_value += pnl
                    closed_positions.append({
                        'symbol': symbol,
                        'type': pos['type'],
                        'pnl': pnl,
                        'return': (pnl / pos['quantity']) * 100
                    })
                    
                    del positions[symbol]
            
            # 开新仓位
            opened_positions = []
            for target in target_long:
                if target['symbol'] not in positions:
                    positions[target['symbol']] = {
                        'type': 'LONG',
                        'entry_price': target['price'],
                        'quantity': self.trade_amount_usdt
                    }
                    opened_positions.append((target['symbol'], 'LONG', target['score']))
            
            for target in target_short:
                if target['symbol'] not in positions:
                    positions[target['symbol']] = {
                        'type': 'SHORT',
                        'entry_price': target['price'],
                        'quantity': self.trade_amount_usdt
                    }
                    opened_positions.append((target['symbol'], 'SHORT', target['score']))
            
            # 记录当前组合价值
            unrealized_pnl = 0
            for symbol, pos in positions.items():
                current_price = all_data[symbol].iloc[current_time_idx]['close']
                if pos['type'] == 'LONG':
                    pnl = (current_price - pos['entry_price']) / pos['entry_price'] * pos['quantity'] * self.leverage
                else:
                    pnl = (pos['entry_price'] - current_price) / pos['entry_price'] * pos['quantity'] * self.leverage
                unrealized_pnl += pnl
            
            total_value = portfolio_value + unrealized_pnl
            equity_curve.append({
                'rebalance': rebalance_idx + 1,
                'value': total_value,
                'return': (total_value - initial_capital) / initial_capital * 100
            })
            
            # 打印调仓信息
            if closed_positions:
                print(f"  📤 平仓: {len(closed_positions)}个")
                for cp in closed_positions:
                    emoji = "✅" if cp['pnl'] > 0 else "❌"
                    print(f"    {emoji} {cp['symbol']} ({cp['type']}): {cp['return']:.2f}%")
            
            if opened_positions:
                print(f"  📥 开仓: {len(opened_positions)}个")
                for symbol, ptype, score in opened_positions:
                    emoji = "📈" if ptype == "LONG" else "📉"
                    print(f"    {emoji} {symbol} ({ptype}): 得分={score:.2f}")
            
            print(f"  💰 组合价值: ${total_value:.2f} ({total_value/initial_capital*100-100:+.2f}%)")
        
        # 平掉所有剩余仓位
        print("\n" + "="*60)
        print("📊 回测结束，平掉所有持仓")
        final_pnl = 0
        for symbol, pos in positions.items():
            current_price = all_data[symbol]['close'].iloc[-1]
            if pos['type'] == 'LONG':
                pnl = (current_price - pos['entry_price']) / pos['entry_price'] * pos['quantity'] * self.leverage
            else:
                pnl = (pos['entry_price'] - current_price) / pos['entry_price'] * pos['quantity'] * self.leverage
            final_pnl += pnl
            
        portfolio_value += final_pnl
        
        # 计算回测指标
        print("\n" + "="*60)
        print("📈 回测结果统计")
        print("="*60)
        
        total_return = (portfolio_value - initial_capital) / initial_capital * 100
        
        equity_df = pd.DataFrame(equity_curve)
        returns = equity_df['return'].diff().dropna()
        
        # 计算最大回撤
        cummax = equity_df['value'].cummax()
        drawdown = (equity_df['value'] - cummax) / cummax * 100
        max_drawdown = drawdown.min()
        
        # 计算夏普比率（假设无风险利率为0）
        if len(returns) > 1:
            sharpe_ratio = returns.mean() / returns.std() * np.sqrt(num_rebalances / (days_back / 365))
        else:
            sharpe_ratio = 0
        
        # 胜率
        winning_trades = len([r for r in returns if r > 0])
        total_trades = len(returns)
        win_rate = (winning_trades / total_trades * 100) if total_trades > 0 else 0
        
        print(f"初始资金: ${initial_capital:.2f}")
        print(f"最终资金: ${portfolio_value:.2f}")
        print(f"总收益率: {total_return:+.2f}%")
        print(f"最大回撤: {max_drawdown:.2f}%")
        print(f"夏普比率: {sharpe_ratio:.2f}")
        print(f"胜率: {win_rate:.1f}% ({winning_trades}/{total_trades})")
        print(f"调仓次数: {num_rebalances}")
        print(f"平均单次收益: {total_return/num_rebalances:.2f}%")
        
        # 年化收益
        annual_return = (portfolio_value / initial_capital) ** (365 / days_back) - 1
        print(f"年化收益率: {annual_return * 100:.2f}%")
        
        print("="*60)
        
        # 显示权益曲线
        if len(equity_curve) > 0:
            print("\n📊 权益曲线:")
            for i in range(0, len(equity_curve), max(1, len(equity_curve)//10)):
                ec = equity_curve[i]
                bar_length = int((ec['return'] + 50) / 2)  # 标准化到0-50
                bar_length = max(0, min(50, bar_length))
                bar = "█" * bar_length
                print(f"  调仓#{ec['rebalance']:2d}: {bar} {ec['return']:+6.2f}%")
        
        return {
            'initial_capital': initial_capital,
            'final_capital': portfolio_value,
            'total_return': total_return,
            'max_drawdown': max_drawdown,
            'sharpe_ratio': sharpe_ratio,
            'win_rate': win_rate,
            'equity_curve': equity_df
        }
    
    def analyze_current_market(self):
        """
        分析当前市场状况（原来的run_backtest功能）
        """
        print("\n" + "="*60)
        print("📊 当前市场分析")
        print("="*60)
        
        # 获取因子排名
        ranked_df = self.rank_symbols()
        
        if ranked_df.empty:
            print("✗ 无法获取排名数据")
            return None
        
        # 显示排名结果
        print("\n🏆 因子排名 Top 10 (做多候选):")
        print(ranked_df.head(10)[[
            'symbol', 'composite_score', 'momentum', 
            'vol_price_corr', 'vol_adj_return', 'last_price'
        ]].to_string(index=False))
        
        print("\n📉 因子排名 Bottom 10 (做空候选):")
        print(ranked_df.tail(10)[[
            'symbol', 'composite_score', 'momentum',
            'vol_price_corr', 'vol_adj_return', 'last_price'
        ]].to_string(index=False))
        
        # 获取目标持仓
        target_positions = self.get_target_positions(ranked_df)
        
        print("\n🎯 推荐持仓:")
        for symbol, pos_type in sorted(target_positions.items()):
            score = ranked_df[ranked_df['symbol'] == symbol]['composite_score'].values[0]
            emoji = "📈" if pos_type == "LONG" else "📉"
            print(f"  {emoji} {symbol}: {pos_type} (得分: {score:.2f})")
        
        # 计算预期收益
        long_scores = [ranked_df[ranked_df['symbol'] == s]['composite_score'].values[0] 
                      for s, t in target_positions.items() if t == 'LONG']
        short_scores = [ranked_df[ranked_df['symbol'] == s]['composite_score'].values[0] 
                       for s, t in target_positions.items() if t == 'SHORT']
        
        if long_scores and short_scores:
            avg_long = np.mean(long_scores)
            avg_short = np.mean(short_scores)
            print(f"\n💰 做多组合平均得分: {avg_long:.2f}")
            print(f"💰 做空组合平均得分: {avg_short:.2f}")
            print(f"💰 预期多空收益差: {avg_long - avg_short:.2f}")
        
        print("="*60)
        
        return ranked_df
    
    def run_live(self, rebalance_hours: int = 12):
        """
        实盘运行
        :param rebalance_hours: 调仓周期（小时）
        """
        print("\n" + "="*60)
        print("🚀 策略实盘运行")
        print(f"⏰ 调仓周期: {rebalance_hours}小时")
        print(f"💵 每币种投入: {self.trade_amount_usdt} USDT")
        print(f"📊 杠杆倍数: {self.leverage}x")
        print("="*60)
        
        iteration = 0
        
        while True:
            try:
                iteration += 1
                print(f"\n\n{'='*60}")
                print(f"🔄 第 {iteration} 次调仓")
                print(f"{'='*60}")
                
                # 计算因子并排名
                ranked_df = self.rank_symbols()
                
                if ranked_df.empty:
                    print("⚠️  本次无法获取数据，等待下次调仓...")
                    time.sleep(rebalance_hours * 3600)
                    continue
                
                # 确定目标持仓
                target_positions = self.get_target_positions(ranked_df)
                
                # 显示推荐持仓
                print("\n🎯 本期推荐持仓:")
                for symbol, pos_type in sorted(target_positions.items()):
                    score = ranked_df[ranked_df['symbol'] == symbol]['composite_score'].values[0]
                    emoji = "📈" if pos_type == "LONG" else "📉"
                    print(f"  {emoji} {symbol}: {pos_type} (得分: {score:.2f})")
                
                # 执行调仓
                self.execute_rebalance(target_positions)
                
                # 等待下一个调仓周期
                next_rebalance = datetime.now() + timedelta(hours=rebalance_hours)
                print(f"\n⏰ 下次调仓时间: {next_rebalance.strftime('%Y-%m-%d %H:%M:%S')}")
                print(f"💤 等待 {rebalance_hours} 小时...")
                
                time.sleep(rebalance_hours * 3600)
                
            except KeyboardInterrupt:
                print("\n\n⚠️  收到停止信号，正在安全退出...")
                print("当前持仓将保留，如需平仓请手动操作")
                break
                
            except Exception as e:
                print(f"\n❌ 错误: {e}")
                print("⏰ 等待5分钟后重试...")
                time.sleep(300)

def main():
    """
    主函数
    """
    # ⚠️ 重要：请替换为你自己的API密钥
    # 建议使用环境变量或配置文件存储密钥，不要硬编码
    api_key = os.getenv("BINANCE_API_KEY", "")
    api_secret = os.getenv("BINANCE_API_SECRET", "")
    
    # 初始化策略
    strategy = CryptoFactorStrategy(
        api_key=api_key,
        api_secret=api_secret,
        trade_amount_usdt=1000  # 每个币种投入1000 USDT
    )
    
    # 选择运行模式
    print("\n" + "="*60)
    print("请选择运行模式:")
    print("1. 历史回测 (模拟历史交易，计算收益)")
    print("2. 当前市场分析 (分析当前状态，不交易)")
    print("3. 实盘运行 (自动交易，请谨慎)")
    print("="*60)
    
    mode = input("\n请输入选项 (1/2/3): ").strip()
    
    if mode == "1":
        # 历史回测模式
        days = int(input("请输入回测天数 (建议30-90天): ").strip() or "30")
        rebalance_hours = int(input("请输入调仓周期(小时, 建议12): ").strip() or "12")
        strategy.run_backtest(days_back=days, rebalance_hours=rebalance_hours)
        
    elif mode == "2":
        # 当前市场分析
        strategy.analyze_current_market()
        
    elif mode == "3":
        # 实盘模式
        confirm = input("\n⚠️  警告: 即将开始实盘交易，确认吗? (yes/no): ").strip().lower()
        if confirm == "yes":
            rebalance_hours = int(input("请输入调仓周期(小时, 建议12): ").strip() or "12")
            strategy.run_live(rebalance_hours=rebalance_hours)
        else:
            print("已取消")
    else:
        print("无效选项")

if __name__ == "__main__":
    main()