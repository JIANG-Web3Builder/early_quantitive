"""
因子分析工具集
Factor Analysis Tools for Cross-Sectional Strategy

包含：
1. 因子IC分析
2. 因子分组回测
3. 因子相关性分析
4. 因子收益归因
5. 可视化工具

Author: Cascade AI Assistant
Date: 2025-10-02
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from scipy import stats
from typing import Dict, List, Tuple, Optional
import warnings

warnings.filterwarnings('ignore')

# 设置中文字体
plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial']
plt.rcParams['axes.unicode_minus'] = False


class FactorAnalyzer:
    """因子分析器"""
    
    def __init__(self):
        self.factor_returns = {}
        self.ic_series = {}
        
    @staticmethod
    def calculate_ic(factor_values: pd.Series, future_returns: pd.Series,
                    method: str = 'pearson') -> float:
        """
        计算信息系数（Information Coefficient）
        
        Parameters:
        -----------
        factor_values: 因子值
        future_returns: 未来收益率
        method: 'pearson' 或 'spearman'
        
        Returns:
        --------
        IC值
        """
        # 删除NaN值
        valid_idx = factor_values.notna() & future_returns.notna()
        factor_clean = factor_values[valid_idx]
        returns_clean = future_returns[valid_idx]
        
        if len(factor_clean) < 2:
            return np.nan
        
        if method == 'pearson':
            ic, _ = stats.pearsonr(factor_clean, returns_clean)
        else:  # spearman
            ic, _ = stats.spearmanr(factor_clean, returns_clean)
        
        return ic
    
    def calculate_ic_series(self, factor_df: pd.DataFrame, 
                           return_df: pd.DataFrame,
                           forward_periods: int = 1) -> pd.DataFrame:
        """
        计算IC时间序列
        
        Parameters:
        -----------
        factor_df: 因子DataFrame (index=时间, columns=标的)
        return_df: 收益率DataFrame
        forward_periods: 前瞻期数
        
        Returns:
        --------
        IC时间序列DataFrame
        """
        ic_data = []
        
        for date in factor_df.index[:-forward_periods]:
            # 当期因子值
            current_factors = factor_df.loc[date]
            
            # 未来收益率
            future_date = factor_df.index[factor_df.index.get_loc(date) + forward_periods]
            future_returns = return_df.loc[future_date]
            
            # 计算IC
            ic_pearson = self.calculate_ic(current_factors, future_returns, 'pearson')
            ic_spearman = self.calculate_ic(current_factors, future_returns, 'spearman')
            
            ic_data.append({
                'date': date,
                'IC_pearson': ic_pearson,
                'IC_spearman': ic_spearman
            })
        
        ic_df = pd.DataFrame(ic_data)
        ic_df.set_index('date', inplace=True)
        
        return ic_df
    
    def calculate_ic_statistics(self, ic_series: pd.Series) -> Dict:
        """
        计算IC统计指标
        
        Parameters:
        -----------
        ic_series: IC时间序列
        
        Returns:
        --------
        统计指标字典
        """
        ic_clean = ic_series.dropna()
        
        if len(ic_clean) == 0:
            return {}
        
        stats_dict = {
            'IC_mean': ic_clean.mean(),
            'IC_std': ic_clean.std(),
            'IC_IR': ic_clean.mean() / ic_clean.std() if ic_clean.std() != 0 else 0,
            'IC_positive_rate': (ic_clean > 0).sum() / len(ic_clean),
            'IC_abs_mean': ic_clean.abs().mean(),
            't_stat': ic_clean.mean() / (ic_clean.std() / np.sqrt(len(ic_clean))),
        }
        
        # t统计量的p值
        stats_dict['p_value'] = 2 * (1 - stats.t.cdf(abs(stats_dict['t_stat']), len(ic_clean) - 1))
        
        return stats_dict
    
    @staticmethod
    def factor_quantile_analysis(factor_values: pd.Series, future_returns: pd.Series,
                                 n_quantiles: int = 5) -> pd.DataFrame:
        """
        因子分组分析
        
        Parameters:
        -----------
        factor_values: 因子值
        future_returns: 未来收益率
        n_quantiles: 分组数量
        
        Returns:
        --------
        分组统计DataFrame
        """
        # 合并数据
        df = pd.DataFrame({
            'factor': factor_values,
            'return': future_returns
        }).dropna()
        
        if len(df) == 0:
            return pd.DataFrame()
        
        # 分组
        df['quantile'] = pd.qcut(df['factor'], n_quantiles, labels=False, duplicates='drop')
        
        # 计算每组统计量
        group_stats = df.groupby('quantile')['return'].agg([
            ('mean_return', 'mean'),
            ('std_return', 'std'),
            ('sharpe', lambda x: x.mean() / x.std() if x.std() != 0 else 0),
            ('count', 'count')
        ])
        
        # 计算多空组合收益（Q1 - Q5）
        if len(group_stats) >= 2:
            long_short_return = group_stats.loc[n_quantiles-1, 'mean_return'] - group_stats.loc[0, 'mean_return']
            group_stats.loc['Long-Short', :] = [long_short_return, np.nan, np.nan, np.nan]
        
        return group_stats
    
    @staticmethod
    def calculate_factor_turnover(factor_ranks_t1: pd.Series, 
                                  factor_ranks_t2: pd.Series) -> float:
        """
        计算因子换手率
        
        Parameters:
        -----------
        factor_ranks_t1: t期因子排名
        factor_ranks_t2: t+1期因子排名
        
        Returns:
        --------
        换手率（0-1）
        """
        # 找到共同的标的
        common_symbols = factor_ranks_t1.index.intersection(factor_ranks_t2.index)
        
        if len(common_symbols) == 0:
            return 1.0
        
        ranks_t1 = factor_ranks_t1.loc[common_symbols]
        ranks_t2 = factor_ranks_t2.loc[common_symbols]
        
        # 计算排名变化
        rank_changes = (ranks_t1 - ranks_t2).abs().sum()
        max_changes = len(common_symbols) * (len(common_symbols) - 1)
        
        turnover = rank_changes / max_changes if max_changes > 0 else 0
        return turnover
    
    @staticmethod
    def factor_correlation_matrix(factor_dict: Dict[str, pd.Series]) -> pd.DataFrame:
        """
        计算因子相关性矩阵
        
        Parameters:
        -----------
        factor_dict: {因子名: 因子值Series}
        
        Returns:
        --------
        相关性矩阵
        """
        factor_df = pd.DataFrame(factor_dict)
        corr_matrix = factor_df.corr()
        return corr_matrix


class FactorVisualizer:
    """因子可视化工具"""
    
    @staticmethod
    def plot_ic_series(ic_df: pd.DataFrame, title: str = "IC时间序列"):
        """绘制IC时间序列图"""
        fig, axes = plt.subplots(2, 1, figsize=(14, 10))
        
        # IC时间序列
        axes[0].plot(ic_df.index, ic_df['IC_pearson'], label='Pearson IC', alpha=0.7)
        axes[0].plot(ic_df.index, ic_df['IC_spearman'], label='Spearman IC', alpha=0.7)
        axes[0].axhline(y=0, color='red', linestyle='--', alpha=0.5)
        axes[0].set_title(f'{title} - IC值')
        axes[0].set_xlabel('日期')
        axes[0].set_ylabel('IC')
        axes[0].legend()
        axes[0].grid(True, alpha=0.3)
        
        # IC累积值
        axes[1].plot(ic_df.index, ic_df['IC_pearson'].cumsum(), 
                    label='Cumulative Pearson IC', alpha=0.7)
        axes[1].plot(ic_df.index, ic_df['IC_spearman'].cumsum(), 
                    label='Cumulative Spearman IC', alpha=0.7)
        axes[1].set_title(f'{title} - IC累积值')
        axes[1].set_xlabel('日期')
        axes[1].set_ylabel('累积IC')
        axes[1].legend()
        axes[1].grid(True, alpha=0.3)
        
        plt.tight_layout()
        plt.savefig(f'{title}_ic_series.png', dpi=300, bbox_inches='tight')
        plt.show()
    
    @staticmethod
    def plot_ic_distribution(ic_series: pd.Series, title: str = "IC分布"):
        """绘制IC分布直方图"""
        fig, axes = plt.subplots(1, 2, figsize=(14, 5))
        
        # 直方图
        axes[0].hist(ic_series.dropna(), bins=50, alpha=0.7, edgecolor='black')
        axes[0].axvline(x=ic_series.mean(), color='red', linestyle='--', 
                       label=f'Mean: {ic_series.mean():.4f}')
        axes[0].axvline(x=0, color='green', linestyle='--', alpha=0.5)
        axes[0].set_title(f'{title} - 直方图')
        axes[0].set_xlabel('IC值')
        axes[0].set_ylabel('频数')
        axes[0].legend()
        axes[0].grid(True, alpha=0.3)
        
        # QQ图
        stats.probplot(ic_series.dropna(), dist="norm", plot=axes[1])
        axes[1].set_title(f'{title} - Q-Q图')
        axes[1].grid(True, alpha=0.3)
        
        plt.tight_layout()
        plt.savefig(f'{title}_ic_distribution.png', dpi=300, bbox_inches='tight')
        plt.show()
    
    @staticmethod
    def plot_quantile_returns(quantile_stats: pd.DataFrame, 
                             title: str = "因子分组收益"):
        """绘制因子分组收益图"""
        fig, ax = plt.subplots(figsize=(12, 6))
        
        # 排除Long-Short行
        quantile_stats_clean = quantile_stats[quantile_stats.index != 'Long-Short']
        
        x = range(len(quantile_stats_clean))
        y = quantile_stats_clean['mean_return']
        err = quantile_stats_clean['std_return']
        
        ax.bar(x, y, yerr=err, alpha=0.7, capsize=5, edgecolor='black')
        ax.set_xticks(x)
        ax.set_xticklabels([f'Q{i+1}' for i in x])
        ax.set_title(f'{title} - 各分组平均收益')
        ax.set_xlabel('因子分组')
        ax.set_ylabel('平均收益率')
        ax.axhline(y=0, color='red', linestyle='--', alpha=0.5)
        ax.grid(True, alpha=0.3, axis='y')
        
        # 添加Long-Short收益标注
        if 'Long-Short' in quantile_stats.index:
            ls_return = quantile_stats.loc['Long-Short', 'mean_return']
            ax.text(0.02, 0.98, f'多空收益: {ls_return:.4f}', 
                   transform=ax.transAxes, verticalalignment='top',
                   bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))
        
        plt.tight_layout()
        plt.savefig(f'{title}_quantile_returns.png', dpi=300, bbox_inches='tight')
        plt.show()
    
    @staticmethod
    def plot_correlation_heatmap(corr_matrix: pd.DataFrame, 
                                title: str = "因子相关性热力图"):
        """绘制因子相关性热力图"""
        fig, ax = plt.subplots(figsize=(10, 8))
        
        sns.heatmap(corr_matrix, annot=True, fmt='.2f', cmap='coolwarm',
                   center=0, square=True, linewidths=1, cbar_kws={"shrink": 0.8},
                   ax=ax)
        
        ax.set_title(title, fontsize=14, fontweight='bold')
        
        plt.tight_layout()
        plt.savefig(f'{title}_correlation_heatmap.png', dpi=300, bbox_inches='tight')
        plt.show()
    
    @staticmethod
    def plot_factor_exposure(factor_values: pd.DataFrame, top_n: int = 20,
                            title: str = "因子暴露度"):
        """
        绘制因子暴露度图
        
        Parameters:
        -----------
        factor_values: 因子值DataFrame (columns=因子, index=标的)
        top_n: 显示前N个标的
        """
        # 计算综合得分
        composite_score = factor_values.mean(axis=1).sort_values(ascending=False)
        top_symbols = composite_score.head(top_n).index
        
        # 提取Top N标的的因子值
        factor_exposure = factor_values.loc[top_symbols]
        
        # 绘图
        fig, ax = plt.subplots(figsize=(12, 8))
        
        factor_exposure.plot(kind='barh', stacked=False, ax=ax, alpha=0.8)
        
        ax.set_title(f'{title} - Top {top_n}标的', fontsize=14, fontweight='bold')
        ax.set_xlabel('因子得分')
        ax.set_ylabel('标的')
        ax.legend(title='因子', bbox_to_anchor=(1.05, 1), loc='upper left')
        ax.grid(True, alpha=0.3, axis='x')
        
        plt.tight_layout()
        plt.savefig(f'{title}_factor_exposure.png', dpi=300, bbox_inches='tight')
        plt.show()


class PerformanceAnalyzer:
    """绩效分析工具"""
    
    @staticmethod
    def calculate_sharpe_ratio(returns: pd.Series, risk_free_rate: float = 0.0,
                              periods_per_year: int = 252) -> float:
        """计算夏普比率"""
        excess_returns = returns - risk_free_rate / periods_per_year
        if excess_returns.std() == 0:
            return 0.0
        sharpe = excess_returns.mean() / excess_returns.std() * np.sqrt(periods_per_year)
        return sharpe
    
    @staticmethod
    def calculate_max_drawdown(equity_curve: pd.Series) -> Tuple[float, pd.Timestamp, pd.Timestamp]:
        """
        计算最大回撤
        
        Returns:
        --------
        (最大回撤, 回撤开始时间, 回撤结束时间)
        """
        cumulative = equity_curve.cummax()
        drawdown = (equity_curve - cumulative) / cumulative
        
        max_dd = drawdown.min()
        end_date = drawdown.idxmin()
        start_date = equity_curve.loc[:end_date].idxmax()
        
        return max_dd, start_date, end_date
    
    @staticmethod
    def calculate_calmar_ratio(returns: pd.Series, periods_per_year: int = 252) -> float:
        """计算卡玛比率（年化收益/最大回撤）"""
        total_return = (1 + returns).prod() - 1
        years = len(returns) / periods_per_year
        annualized_return = (1 + total_return) ** (1 / years) - 1
        
        equity_curve = (1 + returns).cumprod()
        max_dd, _, _ = PerformanceAnalyzer.calculate_max_drawdown(equity_curve)
        
        if max_dd == 0:
            return 0.0
        
        calmar = annualized_return / abs(max_dd)
        return calmar
    
    @staticmethod
    def calculate_information_ratio(active_returns: pd.Series) -> float:
        """计算信息比率"""
        if active_returns.std() == 0:
            return 0.0
        ir = active_returns.mean() / active_returns.std()
        return ir
    
    @staticmethod
    def plot_equity_curve(equity_curve: pd.Series, benchmark: Optional[pd.Series] = None,
                         title: str = "权益曲线"):
        """绘制权益曲线"""
        fig, axes = plt.subplots(2, 1, figsize=(14, 10), sharex=True)
        
        # 权益曲线
        axes[0].plot(equity_curve.index, equity_curve.values, 
                    label='策略', linewidth=2)
        
        if benchmark is not None:
            axes[0].plot(benchmark.index, benchmark.values, 
                        label='基准', linewidth=2, alpha=0.7)
        
        axes[0].set_title(f'{title}', fontsize=14, fontweight='bold')
        axes[0].set_ylabel('权益')
        axes[0].legend()
        axes[0].grid(True, alpha=0.3)
        
        # 回撤
        cumulative = equity_curve.cummax()
        drawdown = (equity_curve - cumulative) / cumulative
        
        axes[1].fill_between(drawdown.index, drawdown.values, 0, 
                            alpha=0.3, color='red', label='回撤')
        axes[1].set_title('回撤曲线', fontsize=12)
        axes[1].set_xlabel('日期')
        axes[1].set_ylabel('回撤')
        axes[1].legend()
        axes[1].grid(True, alpha=0.3)
        
        plt.tight_layout()
        plt.savefig(f'{title}_equity_curve.png', dpi=300, bbox_inches='tight')
        plt.show()
    
    @staticmethod
    def generate_performance_report(returns: pd.Series) -> pd.DataFrame:
        """生成绩效报告"""
        equity_curve = (1 + returns).cumprod()
        
        # 计算指标
        total_return = equity_curve.iloc[-1] - 1
        years = len(returns) / 252
        annualized_return = (1 + total_return) ** (1 / years) - 1
        annualized_vol = returns.std() * np.sqrt(252)
        sharpe = PerformanceAnalyzer.calculate_sharpe_ratio(returns)
        max_dd, _, _ = PerformanceAnalyzer.calculate_max_drawdown(equity_curve)
        calmar = PerformanceAnalyzer.calculate_calmar_ratio(returns)
        
        win_rate = (returns > 0).sum() / len(returns)
        
        report = pd.DataFrame({
            '指标': [
                '累计收益率',
                '年化收益率',
                '年化波动率',
                '夏普比率',
                '最大回撤',
                '卡玛比率',
                '胜率',
                '交易天数'
            ],
            '数值': [
                f'{total_return:.2%}',
                f'{annualized_return:.2%}',
                f'{annualized_vol:.2%}',
                f'{sharpe:.2f}',
                f'{max_dd:.2%}',
                f'{calmar:.2f}',
                f'{win_rate:.2%}',
                f'{len(returns)}'
            ]
        })
        
        return report


# 示例使用
if __name__ == "__main__":
    print("因子分析工具集")
    print("="*60)
    print("主要功能:")
    print("1. FactorAnalyzer - 因子IC分析、分组回测")
    print("2. FactorVisualizer - 因子可视化")
    print("3. PerformanceAnalyzer - 绩效分析")
    print("="*60)
    
    # 示例：生成模拟数据
    np.random.seed(42)
    dates = pd.date_range('2024-01-01', periods=100, freq='D')
    n_assets = 50
    
    # 模拟因子值
    factor_momentum = pd.DataFrame(
        np.random.randn(100, n_assets),
        index=dates,
        columns=[f'Asset_{i}' for i in range(n_assets)]
    )
    
    # 模拟收益率（与因子有一定相关性）
    returns = pd.DataFrame(
        factor_momentum.values * 0.01 + np.random.randn(100, n_assets) * 0.02,
        index=dates,
        columns=factor_momentum.columns
    )
    
    # 分析IC
    analyzer = FactorAnalyzer()
    ic_series = analyzer.calculate_ic_series(factor_momentum, returns, forward_periods=1)
    ic_stats = analyzer.calculate_ic_statistics(ic_series['IC_pearson'])
    
    print("\nIC统计指标:")
    for key, value in ic_stats.items():
        print(f"{key}: {value:.4f}")
    
    # 可视化
    visualizer = FactorVisualizer()
    visualizer.plot_ic_series(ic_series, title="动量因子IC分析")
    
    print("\n分析完成！图表已保存。")
