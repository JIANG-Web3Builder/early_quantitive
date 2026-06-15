import yfinance as yf
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from datetime import datetime
from typing import Dict, List, Tuple
import warnings
import os
import time

warnings.filterwarnings('ignore')

proxy = "http://127.0.0.1:7897"
os.environ['http_proxy'] = proxy
os.environ['https_proxy'] = proxy

# 中文字体
plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial']
plt.rcParams['axes.unicode_minus'] = False


# ==================== 1. 数据管理 ====================
class DataManager:
    def __init__(self, benchmark='^GSPC', start_date='2020-01-01', use_fundamentals=False, 
                 use_local_data=True, local_data_path=r'D:\trade_strategy\data\price_data.csv'):
        self.benchmark = benchmark
        self.start_date = start_date
        self.end_date = datetime.now().strftime('%Y-%m-%d')
        self.use_fundamentals = use_fundamentals  # 是否使用基本面数据
        self.use_local_data = use_local_data  # 是否使用本地数据
        self.local_data_path = local_data_path  # 本地数据路径
    
    def get_sp500_constituents(self) -> List[str]:
        """SP500代表性成分股"""
        # 完整列表（如果遇到API限流，可以只用前20只测试）
        all_stocks = [
            'AAPL', 'MSFT', 'GOOGL', 'AMZN', 'NVDA', 'META', 'TSLA', 'JPM', 'V', 'WMT',
            'UNH', 'JNJ', 'PG', 'XOM', 'HD', 'CVX', 'MA', 'ABBV', 'PFE', 'COST',
            'MRK', 'KO', 'PEP', 'AVGO', 'TMO', 'CSCO', 'MCD', 'ACN', 'ABT', 'DHR',
            'ADBE', 'NKE', 'CRM', 'LIN', 'NEE', 'DIS', 'VZ', 'CMCSA', 'TXN', 'ORCL',
            'INTC', 'PM', 'BMY', 'UPS', 'BA', 'CAT', 'GE', 'HON', 'MMM', 'GS'
        ]
        
        # 如果遇到Rate Limit，取消下面的注释只用20只股票
        # return all_stocks[:20]
        
        return all_stocks
    
    def download_data(self, tickers: List[str]):
        print(f"[数据获取] 获取{len(tickers)}只股票数据...")
        
        # 价格数据 - 优先使用本地CSV，避免API限流
        if self.use_local_data:
            try:
                print(f"  [本地数据] 从 {self.local_data_path} 读取...")
                prices = pd.read_csv(self.local_data_path, index_col=0, parse_dates=True)
                
                # 筛选日期范围
                prices = prices[(prices.index >= self.start_date) & (prices.index <= self.end_date)]
                
                # 筛选需要的股票（只保留在tickers列表中的）
                available_tickers = [t for t in tickers if t in prices.columns]
                prices = prices[available_tickers]
                
                print(f"  ✓ 成功读取 {len(prices)} 天, {len(prices.columns)} 只股票")
                print(f"  ✓ 日期范围: {prices.index[0].strftime('%Y-%m-%d')} 至 {prices.index[-1].strftime('%Y-%m-%d')}")
            except Exception as e:
                print(f"  [警告] 本地数据读取失败: {e}")
                print(f"  [切换] 使用yfinance在线下载...")
                self.use_local_data = False
        
        # 如果不使用本地数据，从yfinance下载
        if not self.use_local_data:
            # 添加重试机制应对API限流
            max_retries = 3
            for retry in range(max_retries):
                try:
                    print(f"  [尝试 {retry+1}/{max_retries}] 在线下载价格数据...")
                    data = yf.download(tickers, start=self.start_date, end=self.end_date, 
                                      progress=False, threads=False)  # threads=False减少并发
                    prices = data['Adj Close'] if 'Adj Close' in data else data['Close']
                    print(f"  ✓ 成功获取 {len(prices.columns)} 只股票的价格数据")
                    break
                except Exception as e:
                    if retry < max_retries - 1:
                        wait_time = (retry + 1) * 10  # 递增等待时间：10秒、20秒、30秒
                        print(f"  [警告] 下载失败: {str(e)[:100]}")
                        print(f"  等待 {wait_time} 秒后重试...")
                        time.sleep(wait_time)
                    else:
                        print(f"  [错误] 多次重试后仍失败，请稍后再试")
                        raise
        
        # 基本面数据 - 存在严重未来函数问题！
        # 问题: 财报有披露延迟(通常1-4个月),yfinance不提供披露日期
        # 解决方案: 默认禁用基本面因子,仅使用价格因子(无未来函数)
        fundamentals = {}
        
        if self.use_fundamentals:
            print("  [严重警告] 基本面数据存在未来函数问题:")
            print("    - 财报披露有1-4个月延迟,yfinance无法获取实际披露日期")
            print("    - 使用基本面因子会导致回测结果过于乐观")
            print("    - 建议: 设置use_fundamentals=False,仅使用价格因子")
            print("  正在获取基本面数据(仅用于参考,不应用于实际交易)...")
            
            for i, ticker in enumerate(tickers, 1):
                try:
                    stock = yf.Ticker(ticker)
                    time.sleep(0.5)  # 每只股票延迟0.5秒，避免API限流
                    info = stock.info
                    
                    # 获取历史财务数据(但仍有披露延迟问题)
                    try:
                        # 获取季度财报数据
                        quarterly_financials = stock.quarterly_financials
                        quarterly_balance = stock.quarterly_balance_sheet
                        
                        # 使用最早可用的财报数据,并假设3个月披露延迟
                        if not quarterly_financials.empty and not quarterly_balance.empty:
                            # 获取回测开始日期
                            backtest_start = pd.to_datetime(self.start_date)
                            
                            # 只使用回测开始前至少90天(3个月披露延迟)的财报
                            valid_columns = [col for col in quarterly_financials.columns 
                                           if pd.to_datetime(col) < backtest_start - pd.Timedelta(days=90)]
                            
                            if valid_columns:
                                latest_financial = quarterly_financials[valid_columns[-1]]
                                latest_balance = quarterly_balance[valid_columns[-1]]
                                
                                # 计算指标
                                net_income = latest_financial.get('Net Income', np.nan)
                                total_equity = latest_balance.get('Total Equity Gross Minority Interest', 
                                                                 latest_balance.get('Stockholders Equity', np.nan))
                                total_revenue = latest_financial.get('Total Revenue', np.nan)
                                
                                roe = net_income / total_equity if (pd.notna(total_equity) and total_equity != 0) else np.nan
                                profit_margin = net_income / total_revenue if (pd.notna(total_revenue) and total_revenue != 0) else np.nan
                            else:
                                roe = np.nan
                                profit_margin = np.nan
                        else:
                            roe = np.nan
                            profit_margin = np.nan
                    except:
                        roe = np.nan
                        profit_margin = np.nan
                    
                    fundamentals[ticker] = {
                        'pe_ratio': info.get('trailingPE', np.nan),
                        'pb_ratio': info.get('priceToBook', np.nan),
                        'roe': roe,
                        'profit_margin': profit_margin,
                        'market_cap': info.get('marketCap', np.nan)
                    }
                    if i % 10 == 0:
                        print(f"  进度: {i}/{len(tickers)}")
                except Exception as e:
                    fundamentals[ticker] = {
                        'pe_ratio': np.nan,
                        'pb_ratio': np.nan,
                        'roe': np.nan,
                        'profit_margin': np.nan,
                        'market_cap': np.nan
                    }
            
            fundamentals = pd.DataFrame(fundamentals).T
        else:
            # 不使用基本面数据,避免未来函数
            print("  [安全模式] 跳过基本面数据,仅使用价格因子(无未来函数问题)")
            for ticker in tickers:
                fundamentals[ticker] = {
                    'pe_ratio': np.nan,
                    'pb_ratio': np.nan,
                    'roe': np.nan,
                    'profit_margin': np.nan,
                    'market_cap': np.nan  # 市值仅用于权重计算
                }
            fundamentals = pd.DataFrame(fundamentals).T
        
        # 基准指数 - 使用复权价格
        # 基准指数单独下载（只有1个，不会触发限流）
        print("  [基准指数] 获取 S&P 500 基准数据...")
        if not self.use_local_data:
            time.sleep(2)  # 如果刚下载过价格数据，延迟2秒
        
        try:
            benchmark_df = yf.download(self.benchmark, start=self.start_date, end=self.end_date, 
                                       progress=False, threads=False)
            if isinstance(benchmark_df, pd.DataFrame):
                benchmark = benchmark_df['Adj Close'] if 'Adj Close' in benchmark_df else benchmark_df['Close']
            else:
                benchmark = benchmark_df
            if isinstance(benchmark, pd.DataFrame):
                benchmark = benchmark.squeeze()
            print(f"  ✓ 基准指数数据获取成功")
        except Exception as e:
            print(f"  [警告] 基准指数下载失败: {e}")
            print(f"  [替代] 使用股票池平均收益作为基准")
            # 如果基准下载失败，使用股票池等权平均作为基准
            benchmark = prices.mean(axis=1)
        
        print(f"✓ 数据完成: {len(prices)}天, {len(prices.columns)}只股票")
        return prices, fundamentals, benchmark


# ==================== 2. 因子工程 ====================
class FactorEngine:
    @staticmethod
    def calculate_momentum(prices, periods=[20, 60, 120]):
        """
        计算动量因子
        pct_change(p): 计算 (price[t] - price[t-p]) / price[t-p]
        在时间t使用的是 t 和 t-p 的历史数据，无未来函数 ✓
        """
        mom = pd.DataFrame(0.0, index=prices.index, columns=prices.columns)
        for p in periods:
            mom += prices.pct_change(p)
        return mom / len(periods)
    
    @staticmethod
    def calculate_volatility(prices, window=60):
        """
        计算波动率因子（低波动）
        rolling(window): 默认向后看窗口，在时间t使用[t-window+1, t]的数据
        无未来函数 ✓
        """
        returns = prices.pct_change()
        return -(returns.rolling(window).std() * np.sqrt(252))
    
    @staticmethod
    def calculate_value(fundamentals):
        value = pd.Series(0.0, index=fundamentals.index)
        if 'pe_ratio' in fundamentals.columns:
            value += (1 / fundamentals['pe_ratio'].replace([0, np.inf, -np.inf], np.nan)).fillna(0)
        if 'pb_ratio' in fundamentals.columns:
            value += (1 / fundamentals['pb_ratio'].replace([0, np.inf, -np.inf], np.nan)).fillna(0)
        return value
    
    @staticmethod
    def calculate_quality(fundamentals):
        quality = pd.Series(0.0, index=fundamentals.index)
        if 'roe' in fundamentals.columns:
            quality += fundamentals['roe'].fillna(0)
        if 'profit_margin' in fundamentals.columns:
            quality += fundamentals['profit_margin'].fillna(0) * 100
        return quality
    
    @staticmethod
    def standardize(factor):
        mean, std = factor.mean(), factor.std()
        return (factor - mean) / std if std > 0 else factor
    
    @staticmethod
    def winsorize(factor, lower=0.025, upper=0.975):
        return factor.clip(factor.quantile(lower), factor.quantile(upper))


# ==================== 3. Barra风险模型 ====================
class BarraRiskModel:
    @staticmethod
    def calculate_style_factors(prices, fundamentals, cutoff_date=None):
        """
        计算Barra风格因子
        
        参数:
            cutoff_date: 截止日期,只使用该日期之前的数据计算因子
                        如果为None,使用整个历史数据(有未来函数风险)
        
        注意: 如果不指定cutoff_date,这个函数会使用回测期数据,结果仅供参考
        """
        if cutoff_date is None:
            print("\n[Barra] 计算8大风格因子(警告:使用回测期数据,结果仅供参考)...")
        else:
            print(f"\n[Barra] 计算8大风格因子(截止到{cutoff_date})...")
            prices = prices[:cutoff_date]
        
        factors = pd.DataFrame(index=fundamentals.index)
        returns = prices.pct_change()
        
        # 1. Size
        if 'market_cap' in fundamentals.columns:
            factors['Size'] = np.log(fundamentals['market_cap'].replace(0, np.nan))
        
        # 2. Beta
        market_ret = returns.mean(axis=1)
        betas = []
        for ticker in fundamentals.index:  # 遍历fundamentals.index而不是prices.columns
            if ticker in prices.columns:
                stock_ret = returns[ticker].dropna()
                if len(stock_ret) > 60:
                    # 使用最后60天数据计算Beta
                    recent = stock_ret.tail(60)
                    mkt = market_ret.loc[recent.index]
                    beta = recent.cov(mkt) / mkt.var() if mkt.var() > 0 else 1.0
                else:
                    beta = 1.0
                betas.append(beta)
            else:
                betas.append(np.nan)
        factors['Beta'] = betas
        
        # 3. Momentum
        mom = []
        for ticker in fundamentals.index:  # 遍历fundamentals.index
            if ticker in prices.columns:
                p = prices[ticker].dropna()
                ret = (p.iloc[-21] / p.iloc[-121] - 1) if len(p) > 121 else 0
                mom.append(ret)
            else:
                mom.append(np.nan)
        factors['Momentum'] = mom
        
        # 4. Volatility
        vol = []
        for ticker in fundamentals.index:  # 遍历fundamentals.index
            if ticker in prices.columns:
                r = returns[ticker].dropna()
                v = r.tail(60).std() * np.sqrt(252) if len(r) > 60 else np.nan
                vol.append(v)
            else:
                vol.append(np.nan)
        factors['Volatility'] = vol
        
        # 5. Value
        if 'pe_ratio' in fundamentals.columns:
            factors['Value'] = 1 / fundamentals['pe_ratio'].replace([0, np.inf, -np.inf], np.nan)
        
        # 6. Growth
        if 'roe' in fundamentals.columns:
            factors['Growth'] = fundamentals['roe']
        
        # 7. Liquidity
        liq = []
        for ticker in fundamentals.index:  # 遍历fundamentals.index
            if ticker in prices.columns:
                r = returns[ticker].dropna()
                l = r.tail(20).abs().mean() if len(r) > 20 else np.nan
                liq.append(l)
            else:
                liq.append(np.nan)
        factors['Liquidity'] = liq
        
        # 8. Quality
        if 'profit_margin' in fundamentals.columns and 'roe' in fundamentals.columns:
            factors['Quality'] = (fundamentals['profit_margin'].fillna(0) + fundamentals['roe'].fillna(0)) / 2
        
        # 标准化
        for col in factors.columns:
            m, s = factors[col].mean(), factors[col].std()
            if s > 0:
                factors[col] = (factors[col] - m) / s
        
        print(f"✓ 完成: {len(factors.columns)}个因子")
        return factors
    
    @staticmethod
    def attribution_analysis(portfolio_ret, benchmark_ret, weights, style_factors):
        print("\n[Barra] 收益归因分析...")
        excess = portfolio_ret - benchmark_ret
        total_excess = excess.sum()
        
        # 因子暴露 - 检查是否有有效权重
        valid_weights = weights[weights.sum(axis=1) > 0]
        if len(valid_weights) == 0:
            print("  [警告] 没有生成任何有效的调仓信号,跳过归因分析")
            return {
                '总超额收益': total_excess,
                '年化超额': excess.mean() * 252,
                '超额波动': excess.std() * np.sqrt(252),
                '信息比率': 0,
                '因子暴露': {},
                '因子贡献': {}
            }
        
        last_w = valid_weights.iloc[-1]
        exposures = {}
        
        for factor in style_factors.columns:
            vals = style_factors[factor]
            common = last_w.index.intersection(vals.index)
            if len(common) > 0:
                w = last_w[common] / last_w[common].sum()
                exposures[factor] = (w * vals[common]).sum()
            else:
                exposures[factor] = 0
        
        # 因子贡献
        total_exp = sum(abs(e) for e in exposures.values())
        contributions = {}
        if total_exp > 0:
            for f, e in exposures.items():
                contributions[f] = total_excess * (e / total_exp)
        
        result = {
            '总超额收益': total_excess,
            '年化超额': excess.mean() * 252,
            '超额波动': excess.std() * np.sqrt(252),
            '信息比率': (excess.mean() * 252) / (excess.std() * np.sqrt(252)) if excess.std() > 0 else 0,
            '因子暴露': exposures,
            '因子贡献': contributions
        }
        
        print(f"✓ 总超额收益: {total_excess:.4%}")
        return result


# ==================== 4. 组合优化 ====================
class PortfolioOptimizer:
    def calculate_composite_score(self, factors, weights=None):
        if weights is None:
            weights = {k: 1/len(factors) for k in factors.keys()}
        
        score = pd.Series(0, index=factors[list(factors.keys())[0]].index)
        for name, values in factors.items():
            if name in weights:
                score += weights[name] * values
        return score
    
    def optimize_weights(self, scores, market_caps, top_n=30):
        valid = scores.index.intersection(market_caps.index)
        scores_valid = scores[valid]
        
        top_stocks = scores_valid.nlargest(min(top_n, len(scores_valid))).index
        caps = market_caps[top_stocks]
        
        cap_w = caps / caps.sum()
        equal_w = pd.Series(1/len(top_stocks), index=top_stocks)
        
        weights = 0.7 * cap_w + 0.3 * equal_w
        return weights / weights.sum()


# ==================== 5. 回测引擎 ====================
class BacktestEngine:
    def __init__(self, initial_capital=10000):
        self.initial_capital = initial_capital
    
    def run_backtest(self, prices, signals, benchmark, rebalance_freq='M'):
        """
        运行回测
        
        逻辑说明:
        1. signals[date]存储的是date日的调仓信号,基于date-1及之前的数据计算
        2. 在date日按照收盘价执行调仓
        3. 这模拟了实际交易中"盘中计算信号,收盘时交易"的场景
        4. 无未来函数问题 ✓
        """
        print("\n[回测] 执行中...")
        
        # 调仓日期
        if rebalance_freq == 'M':
            rebal_dates = [d for d in prices.index if d == prices.index[prices.index.to_period('M') == d.to_period('M')].max()]
        else:
            rebal_dates = prices.index.tolist()
        
        portfolio_vals, benchmark_vals = [], []
        positions = {}
        current_capital = self.initial_capital
        benchmark_capital = self.initial_capital
        benchmark_init = benchmark.iloc[0]
        
        for date in prices.index:
            # 调仓: 使用基于date-1数据的信号,在date日收盘价执行
            if date in rebal_dates and date in signals.index:
                weights = signals.loc[date][signals.loc[date] > 0]
                positions = {}
                
                for ticker in weights.index:
                    if ticker in prices.columns:
                        price = prices.loc[date, ticker]
                        if not pd.isna(price) and price > 0:
                            positions[ticker] = (current_capital * weights[ticker]) / price
            
            # 组合价值
            port_val = sum(positions.get(t, 0) * prices.loc[date, t] for t in positions if t in prices.columns and not pd.isna(prices.loc[date, t]))
            if port_val > 0:
                current_capital = port_val
            portfolio_vals.append(current_capital)
            
            # 基准价值
            bench_val = benchmark_capital * (benchmark.loc[date] / benchmark_init)
            benchmark_vals.append(bench_val)
        
        results = pd.DataFrame({
            'portfolio_value': portfolio_vals,
            'benchmark_value': benchmark_vals
        }, index=prices.index)
        
        results['portfolio_return'] = results['portfolio_value'].pct_change()
        results['benchmark_return'] = results['benchmark_value'].pct_change()
        
        print(f"✓ 回测完成: {len(rebal_dates)}次调仓")
        return results


# ==================== 6. 性能分析 ====================
class PerformanceAnalyzer:
    @staticmethod
    def calculate_metrics(returns, benchmark_returns, rf_rate=0.02):
        days = len(returns)
        years = max(days / 252, 0.01)
        
        total_ret = (1 + returns).prod() - 1
        annual_ret = (1 + total_ret) ** (1/years) - 1 if years >= 1 else total_ret * (252/days)
        annual_vol = returns.std() * np.sqrt(252)
        sharpe = (annual_ret - rf_rate) / annual_vol if annual_vol > 0 else 0
        
        cum = (1 + returns).cumprod()
        dd = (cum - cum.expanding().max()) / cum.expanding().max()
        max_dd = dd.min()
        
        excess = returns - benchmark_returns
        tracking_error = excess.std() * np.sqrt(252)
        info_ratio = (excess.mean() * 252) / tracking_error if tracking_error > 0 else 0
        
        bench_total = (1 + benchmark_returns).prod() - 1
        bench_annual = (1 + bench_total) ** (1/years) - 1 if years >= 1 else bench_total * (252/days)
        alpha = annual_ret - bench_annual
        
        return {
            '数据周期': f"{days}天",
            '年限': f"{years:.2f}年",
            '年化收益率': f"{annual_ret:.2%}",
            '年化波动率': f"{annual_vol:.2%}",
            '夏普比率': f"{sharpe:.3f}",
            '最大回撤': f"{max_dd:.2%}",
            '跟踪误差': f"{tracking_error:.2%}",
            '信息比率': f"{info_ratio:.3f}",
            'Alpha': f"{alpha:.2%}",
            '基准年化收益': f"{bench_annual:.2%}"
        }
    
    @staticmethod
    def print_report(metrics):
        print("\n" + "="*70)
        print("*** 绩效报告 | Performance Report ***")
        print("="*70)
        for k, v in metrics.items():
            print(f"{k:.<30} {v:>20}")
        print("="*70)


# ==================== 7. 可视化 ====================
class Visualizer:
    @staticmethod
    def plot_results(results, attribution=None):
        print("\n[可视化] 生成独立图表...")
        
        # 数据准备
        port_cum = (1 + results['portfolio_return'].fillna(0)).cumprod()
        bench_cum = (1 + results['benchmark_return'].fillna(0)).cumprod()
        port_cum_vals = port_cum.values.astype(float)
        bench_cum_vals = bench_cum.values.astype(float)
        dates = results.index
        
        # ========== 图1: 累计收益 ==========
        fig1, ax1 = plt.subplots(figsize=(14, 6))
        ax1.plot(dates, port_cum_vals, label='策略组合', linewidth=2.5, color='#2E86AB')
        ax1.plot(dates, bench_cum_vals, label='S&P 500基准', linewidth=2.5, color='#A23B72', alpha=0.8)
        ax1.fill_between(dates, port_cum_vals, bench_cum_vals, where=(port_cum_vals >= bench_cum_vals), 
                         alpha=0.3, color='green', label='跑赢区域')
        ax1.fill_between(dates, port_cum_vals, bench_cum_vals, where=(port_cum_vals < bench_cum_vals), 
                         alpha=0.3, color='red', label='跑输区域')
        ax1.set_title('标普500指数增强策略 - 累计收益曲线 (2020-至今)', fontsize=16, fontweight='bold', pad=15)
        ax1.set_xlabel('日期', fontsize=12)
        ax1.set_ylabel('累计收益', fontsize=12)
        ax1.legend(fontsize=11, loc='upper left')
        ax1.grid(True, alpha=0.3, linestyle='--')
        ax1.set_facecolor('#F8F9FA')
        plt.tight_layout()
        plt.savefig('1_累计收益曲线.png', dpi=300, bbox_inches='tight')
        print("  ✓ 已保存: 1_累计收益曲线.png")
        plt.close()
        
        # ========== 图2: 超额收益 ==========
        fig2, ax2 = plt.subplots(figsize=(14, 6))
        excess = (port_cum_vals - bench_cum_vals) / bench_cum_vals * 100
        ax2.plot(dates, excess, color='#06A77D', linewidth=2.5, label='超额收益')
        ax2.axhline(0, color='#D62828', linestyle='--', linewidth=2, alpha=0.7, label='基准线')
        ax2.fill_between(dates, excess, 0, where=(excess >= 0), alpha=0.4, color='green')
        ax2.fill_between(dates, excess, 0, where=(excess < 0), alpha=0.4, color='red')
        ax2.set_title('相对基准超额收益 (%)', fontsize=16, fontweight='bold', pad=15)
        ax2.set_xlabel('日期', fontsize=12)
        ax2.set_ylabel('超额收益 (%)', fontsize=12)
        ax2.legend(fontsize=11)
        ax2.grid(True, alpha=0.3, linestyle='--')
        ax2.set_facecolor('#F8F9FA')
        plt.tight_layout()
        plt.savefig('2_超额收益.png', dpi=300, bbox_inches='tight')
        print("  ✓ 已保存: 2_超额收益.png")
        plt.close()
        
        # ========== 图3: 回撤分析 ==========
        fig3, ax3 = plt.subplots(figsize=(14, 6))
        port_cummax = pd.Series(port_cum_vals).cummax().values
        bench_cummax = pd.Series(bench_cum_vals).cummax().values
        port_dd = (port_cum_vals / port_cummax - 1) * 100
        bench_dd = (bench_cum_vals / bench_cummax - 1) * 100
        ax3.plot(dates, port_dd, label='策略回撤', linewidth=2.5, color='#F77F00')
        ax3.plot(dates, bench_dd, label='基准回撤', linewidth=2.5, color='#D62828', alpha=0.7)
        ax3.fill_between(dates, port_dd, 0, alpha=0.4, color='red')
        ax3.set_title('回撤对比分析', fontsize=16, fontweight='bold', pad=15)
        ax3.set_xlabel('日期', fontsize=12)
        ax3.set_ylabel('回撤 (%)', fontsize=12)
        ax3.legend(fontsize=11)
        ax3.grid(True, alpha=0.3, linestyle='--')
        ax3.set_facecolor('#F8F9FA')
        plt.tight_layout()
        plt.savefig('3_回撤分析.png', dpi=300, bbox_inches='tight')
        print("  ✓ 已保存: 3_回撤分析.png")
        plt.close()
        
        # ========== 图4: 滚动夏普比率 ==========
        fig4, ax4 = plt.subplots(figsize=(14, 6))
        rolling_mean = results['portfolio_return'].rolling(60).mean()
        rolling_std = results['portfolio_return'].rolling(60).std()
        rolling_sharpe = (rolling_mean / rolling_std * np.sqrt(252)).fillna(0)
        ax4.plot(dates, rolling_sharpe.values, linewidth=2.5, color='#4361EE', label='60日滚动夏普')
        ax4.axhline(1, color='green', linestyle='--', linewidth=2, alpha=0.6, label='夏普=1')
        ax4.axhline(0, color='red', linestyle='--', linewidth=2, alpha=0.6, label='夏普=0')
        ax4.set_title('滚动夏普比率 (60日窗口)', fontsize=16, fontweight='bold', pad=15)
        ax4.set_xlabel('日期', fontsize=12)
        ax4.set_ylabel('夏普比率', fontsize=12)
        ax4.legend(fontsize=11)
        ax4.grid(True, alpha=0.3, linestyle='--')
        ax4.set_facecolor('#F8F9FA')
        plt.tight_layout()
        plt.savefig('4_滚动夏普比率.png', dpi=300, bbox_inches='tight')
        print("  ✓ 已保存: 4_滚动夏普比率.png")
        plt.close()
        
        # ========== 图5: Barra因子暴露 ==========
        if attribution and '因子暴露' in attribution:
            fig5, ax5 = plt.subplots(figsize=(12, 7))
            factors = list(attribution['因子暴露'].keys())
            exposures = list(attribution['因子暴露'].values())
            colors = ['#06A77D' if x > 0 else '#D62828' for x in exposures]
            bars = ax5.barh(factors, exposures, color=colors, alpha=0.7, edgecolor='black', linewidth=1.5)
            ax5.axvline(0, color='black', linewidth=2)
            ax5.set_title('Barra风格因子暴露分析', fontsize=16, fontweight='bold', pad=15)
            ax5.set_xlabel('因子暴露度 (标准化)', fontsize=12)
            ax5.set_ylabel('风格因子', fontsize=12)
            ax5.grid(True, alpha=0.3, axis='x', linestyle='--')
            ax5.set_facecolor('#F8F9FA')
            
            # 添加数值标签
            for bar, val in zip(bars, exposures):
                label_x = val + (0.05 if val > 0 else -0.05)
                ax5.text(label_x, bar.get_y() + bar.get_height()/2, f'{val:.3f}',
                        va='center', ha='left' if val > 0 else 'right', 
                        fontsize=10, fontweight='bold')
            
            plt.tight_layout()
            plt.savefig('5_Barra因子暴露.png', dpi=300, bbox_inches='tight')
            print("  ✓ 已保存: 5_Barra因子暴露.png")
            plt.close()
        
        print("\n✓ 所有图表生成完成！共5张独立图片")


# ==================== 8. 主策略 ====================
class SP500EnhancementStrategy:
    def __init__(self, start_date='2020-01-01', use_fundamentals=False, 
                 use_local_data=True, local_data_path=r'D:\trade_strategy\data\price_data.csv'):
        """
        初始化策略
        
        参数:
            start_date: 回测开始日期
            use_fundamentals: 是否使用基本面因子
                - False(推荐): 仅使用价格因子,无未来函数
                - True(不推荐): 使用基本面因子,存在财报披露延迟问题
            use_local_data: 是否使用本地CSV数据(默认True,避免API限流)
            local_data_path: 本地数据文件路径
        """
        self.data_mgr = DataManager(start_date=start_date, use_fundamentals=use_fundamentals,
                                     use_local_data=use_local_data, local_data_path=local_data_path)
        self.use_fundamentals = use_fundamentals
        self.factor_engine = FactorEngine()
        self.barra = BarraRiskModel()
        self.optimizer = PortfolioOptimizer()
        self.backtest = BacktestEngine()
        self.analyzer = PerformanceAnalyzer()
        self.visualizer = Visualizer()
    
    def run(self):
        print("="*80)
        print(">>> 标普500指数增强策略 | S&P 500 Enhancement Strategy <<<")
        print("="*80)
        
        # 1. 数据
        print("\n[1/6] 数据准备...")
        tickers = self.data_mgr.get_sp500_constituents()
        prices, fundamentals, benchmark = self.data_mgr.download_data(tickers)
        
        # 只使用ffill向前填充,不使用bfill避免未来函数
        prices = prices.dropna(axis=1, how='all').ffill()
        print("  [安全] 仅使用ffill()填充缺失价格,避免bfill()的未来函数问题")
        
        # 2. 信号
        print("\n[2/6] 因子计算与信号生成...")
        
        # 价格因子(无未来函数)
        print("  [✓] 计算Momentum因子 - 基于历史价格,无未来函数")
        momentum = self.factor_engine.calculate_momentum(prices)
        print("  [✓] 计算Volatility因子 - 基于历史价格,无未来函数")
        volatility = self.factor_engine.calculate_volatility(prices)
        
        # 基本面因子(可选,有未来函数风险)
        if self.use_fundamentals:
            print("  [⚠] 计算Value因子 - 有财报披露延迟问题")
            value = self.factor_engine.calculate_value(fundamentals)
            print("  [⚠] 计算Quality因子 - 有财报披露延迟问题")
            quality = self.factor_engine.calculate_quality(fundamentals)
        else:
            print("  [✓] 跳过Value和Quality因子 - 避免未来函数")
            value = pd.Series(0, index=fundamentals.index)
            quality = pd.Series(0, index=fundamentals.index)
        
        # 获取市值用于权重计算(使用回测开始前的静态数据)
        if 'market_cap' in fundamentals.columns:
            # 使用中位数填充,但这是静态的基本面数据,在回测开始时已固定
            market_caps = fundamentals['market_cap'].copy()
            market_caps = market_caps.fillna(market_caps.median())
        else:
            # 如果没有市值数据,使用等权
            market_caps = pd.Series(1, index=fundamentals.index)
        
        signals = pd.DataFrame(index=prices.index, columns=prices.columns)
        
        # 避免未来函数: 使用date-1的因子值来生成date的信号
        # 这样在date日调仓时,使用的是截止到date-1的历史信息
        for i, date in enumerate(prices.index[120:], start=120):
            if i == 0:  # 跳过第一天
                continue
            
            # 使用前一天的因子值(基于date-1及之前的数据)
            prev_date = prices.index[i-1]
            mom = momentum.loc[prev_date]
            vol = volatility.loc[prev_date]
            
            valid = mom.dropna().index.intersection(vol.dropna().index).intersection(value.index).intersection(quality.index)
            
            # 动态调整最小股票数：至少5只，或者可用股票的50%
            min_stocks = max(5, min(10, len(prices.columns) // 2))
            if len(valid) >= min_stocks:
                try:
                    # 构建因子字典
                    factors = {
                        'momentum': self.factor_engine.standardize(self.factor_engine.winsorize(mom[valid].dropna())),
                        'low_volatility': self.factor_engine.standardize(self.factor_engine.winsorize(vol[valid].dropna()))
                    }
                    
                    # 根据是否使用基本面数据设置权重
                    if self.use_fundamentals:
                        factors['value'] = self.factor_engine.standardize(self.factor_engine.winsorize(value[valid]))
                        factors['quality'] = self.factor_engine.standardize(self.factor_engine.winsorize(quality[valid]))
                        # 使用基本面因子,但权重较低
                        weights_dict = {'momentum': 0.40, 'low_volatility': 0.35, 'value': 0.15, 'quality': 0.10}
                    else:
                        # 仅使用价格因子,无未来函数问题
                        weights_dict = {'momentum': 0.55, 'low_volatility': 0.45}
                    
                    composite = self.optimizer.calculate_composite_score(factors, weights_dict)
                    weights = self.optimizer.optimize_weights(composite, market_caps, top_n=30)
                    
                    # 将信号存储在date(今天),表示今天按照收盘价调仓
                    if len(weights) > 0:
                        signals.loc[date, weights.index] = weights.values
                except:
                    pass
        
        signals = signals.fillna(0)
        print(f"✓ 信号生成完成")
        
        # 3. 回测
        print("\n[3/6] 回测执行...")
        results = self.backtest.run_backtest(prices, signals, benchmark)
        
        # 4. 性能
        print("\n[4/6] 性能指标...")
        port_ret = results['portfolio_return'].dropna()
        bench_ret = results['benchmark_return'].dropna()
        metrics = self.analyzer.calculate_metrics(port_ret, bench_ret)
        self.analyzer.print_report(metrics)
        
        # 5. Barra归因
        print("\n[5/6] Barra归因分析...")
        print("  [提示] Barra归因使用整个回测期数据计算因子,存在未来函数,结果仅供参考")
        print("  [说明] Size正+Beta负 = 大盘低波动股票(防御性策略的典型特征)")
        style_factors = self.barra.calculate_style_factors(prices, fundamentals, cutoff_date=None)
        attribution = self.barra.attribution_analysis(port_ret, bench_ret, signals, style_factors)
        
        print("\n" + "="*70)
        print("*** Barra归因报告 (仅供参考,有未来函数) ***")
        print("="*70)
        print(f"总超额收益: {attribution['总超额收益']:.4%}")
        print(f"年化超额:   {attribution['年化超额']:.4%}")
        print(f"信息比率:   {attribution['信息比率']:.3f}")
        
        if '因子贡献' in attribution:
            print("\n因子贡献:")
            sorted_contrib = sorted(attribution['因子贡献'].items(), key=lambda x: abs(x[1]), reverse=True)
            for factor, contrib in sorted_contrib:
                bar = '█' * int(abs(contrib) * 500)
                print(f"  {factor:.<20} {contrib:>7.4%}  {bar}")
        print("="*70)
        
        # 6. 可视化
        print("\n[6/6] 生成可视化...")
        self.visualizer.plot_results(results, attribution)
        
        print("\n" + "="*80)
        print("*** 策略回测完成！***")
        print("="*80)
        
        return results, metrics, attribution


# ==================== 9. 执行 ====================
if __name__ == "__main__":
    # 默认使用本地CSV数据,避免API限流
    # 参数说明:
    #   use_fundamentals=False: 仅使用价格因子,无未来函数
    #   use_local_data=True: 使用本地CSV数据
    #   如需在线下载,设置 use_local_data=False
    
    strategy = SP500EnhancementStrategy(
        start_date='2020-01-01', 
        use_fundamentals=True,
        use_local_data=False,  # 使用本地数据
        local_data_path=r'D:\trade_strategy\data\price_data.csv'
    )
    results, metrics, attribution = strategy.run()
