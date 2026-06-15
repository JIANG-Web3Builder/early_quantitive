import os
import json
from dataclasses import dataclass
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from factor_analysis_tools import FactorAnalyzer, PerformanceAnalyzer


@dataclass
class Config:
    price_csv: str = "data/price_data.csv"
    results_dir: str = "results_jt1993"
    top_quantile: float = 0.1  # Top 10%
    bottom_quantile: float = 0.1  # Bottom 10%
    periods_per_year: int = 12  # Monthly frequency
    use_spearman_ic: bool = True  # Spearman IC is standard for cross-section


def load_prices(csv_path: str) -> pd.DataFrame:
    df = pd.read_csv(csv_path)
    if 'Date' not in df.columns:
        raise ValueError("price_data.csv 缺少 'Date' 列")
    df['Date'] = pd.to_datetime(df['Date'])
    df.set_index('Date', inplace=True)
    df.sort_index(inplace=True)
    # 去除全空列
    df = df.dropna(axis=1, how='all')
    return df


def to_monthly_prices(daily_prices: pd.DataFrame) -> pd.DataFrame:
    monthly = daily_prices.resample('M').last()
    monthly = monthly.dropna(how='all')
    return monthly


def compute_monthly_returns(monthly_prices: pd.DataFrame) -> pd.DataFrame:
    return monthly_prices.pct_change()


def compute_r12_2_factor(monthly_prices: pd.DataFrame) -> pd.DataFrame:
    """
    J&T(1993) Momentum: 12-2 lookback cumulative return.
    Factor at month t = P(t-2) / P(t-13) - 1, computed cross-sectionally.
    """
    factor = monthly_prices.shift(2) / monthly_prices.shift(13) - 1
    return factor


def long_short_portfolio_returns(
    factor: pd.DataFrame,
    future_returns: pd.DataFrame,
    top_q: float = 0.1,
    bottom_q: float = 0.1,
) -> Tuple[pd.Series, pd.Series, pd.DataFrame, float]:
    """
    Build monthly long-short (Top - Bottom) and long-only Top portfolios with configurable top/bottom quantiles.

    Notes:
    - Portfolio selection uses quantile buckets based on 'top_q'/'bottom_q'.
    - Reporting of cross-sectional performance keeps a fixed 10-decile breakdown for comparability.
    Returns:
    - ls: long-short monthly returns
    - long_only: top-quantile long-only monthly returns
    - decile_mean_next_month: average next-month return by 10 deciles (1..10)
    - avg_turnover: average monthly turnover of the top portfolio (constituent change rate)
    """
    dates = factor.index
    ls_rets = []
    long_rets = []
    idx_list = []

    # 用于分组统计（按月），固定10分位
    decile_rows: List[pd.Series] = []

    # 计算Top组合的换手（基于成员变化率）
    prev_top_names: set = set()
    turnover_list: List[float] = []

    for i in range(len(dates) - 1):
        t = dates[i]
        t_next = dates[i + 1]
        cross = factor.loc[t].dropna()
        if t_next not in future_returns.index:
            continue
        fwd = future_returns.loc[t_next].dropna()
        universe = cross.index.intersection(fwd.index)
        if len(universe) < 20:  # 至少20只股票保证分组稳定
            continue
        x = cross.loc[universe]
        y = fwd.loc[universe]

        # 10分位用于统计
        try:
            ranks10 = pd.qcut(x, 10, labels=False, duplicates='drop')
        except Exception:
            # 若分位切割失败，跳过该月
            continue

        # 分组统计：各分位的下一月收益均值（固定10组，可能缺失部分）
        grp10 = pd.DataFrame({'q': ranks10, 'ret': y}).groupby('q')['ret'].mean()
        row = pd.Series(index=range(10), dtype=float)
        for qidx, val in grp10.items():
            if 0 <= qidx <= 9:
                row[qidx] = val
        decile_rows.append(row)

        # 动态分位用于组合构建
        # 量化桶数量按较小的分位确定，至少为2，至多20
        min_q = max(min(top_q, bottom_q), 1e-6)
        bucket_n = int(round(1.0 / min_q))
        bucket_n = int(np.clip(bucket_n, 2, 20))
        try:
            ranks_port = pd.qcut(x, bucket_n, labels=False, duplicates='drop')
        except Exception:
            # 使用唯一值较少时的回退：按百分位排名近似分桶
            ranks_port = pd.Series(pd.qcut(x.rank(method='first'), bucket_n, labels=False, duplicates='drop'), index=x.index)

        n_groups = int(ranks_port.max()) + 1 if len(ranks_port) else 0
        if n_groups < 2:
            continue

        top_count = max(1, int(round(top_q * n_groups)))
        bot_count = max(1, int(round(bottom_q * n_groups)))
        top_labels = list(range(n_groups - top_count, n_groups))
        bot_labels = list(range(0, bot_count))

        # Top/Bottom 名单
        top_names = x.index[ranks_port.isin(top_labels)]
        bottom_names = x.index[ranks_port.isin(bot_labels)]

        # 组合收益（等权）
        long_ret = y.loc[top_names].mean() if len(top_names) else np.nan
        short_ret = y.loc[bottom_names].mean() if len(bottom_names) else np.nan
        ls_ret = long_ret - short_ret if (np.isfinite(long_ret) and np.isfinite(short_ret)) else np.nan

        ls_rets.append(ls_ret)
        long_rets.append(long_ret)
        idx_list.append(t_next)

        # 计算Top组合换手：当期Top与上期Top的成员变化比例
        if len(prev_top_names) > 0 and len(top_names) > 0:
            inter = len(prev_top_names.intersection(set(top_names)))
            k = len(top_names)
            turnover = 1.0 - inter / k
            turnover_list.append(turnover)
        if len(top_names) > 0:
            prev_top_names = set(top_names)

    ls = pd.Series(ls_rets, index=pd.DatetimeIndex(idx_list), name='LS')
    long_only = pd.Series(long_rets, index=pd.DatetimeIndex(idx_list), name='LongTop')
    decile_mean_next_month = pd.DataFrame(decile_rows, index=pd.DatetimeIndex(idx_list)).mean(axis=0)
    avg_turnover = float(np.nanmean(turnover_list)) if len(turnover_list) else np.nan

    return ls, long_only, decile_mean_next_month, avg_turnover


def calc_performance(returns: pd.Series, periods_per_year: int = 12) -> Dict:
    r = returns.dropna()
    if len(r) == 0:
        return {}
    equity = (1 + r).cumprod()
    total_return = float(equity.iloc[-1] - 1)
    years = len(r) / periods_per_year
    cagr = (1 + total_return) ** (1 / years) - 1 if years > 0 else np.nan
    vol = float(r.std() * np.sqrt(periods_per_year)) if r.std() > 0 else 0.0
    sharpe = float(r.mean() / r.std() * np.sqrt(periods_per_year)) if r.std() > 0 else 0.0
    roll_max = equity.cummax()
    dd = equity / roll_max - 1
    max_dd = float(dd.min())
    calmar = float(cagr / abs(max_dd)) if max_dd < 0 else np.nan
    win_rate = float((r > 0).mean())
    t_stat = float(r.mean() / (r.std() / np.sqrt(len(r)))) if r.std() > 0 else np.nan

    return {
        'total_return': total_return,
        'cagr': cagr,
        'ann_vol': vol,
        'sharpe': sharpe,
        'max_drawdown': max_dd,
        'calmar': calmar,
        'win_rate': win_rate,
        't_stat': t_stat,
        'months': int(len(r)),
        'start': str(r.index.min().date()) if len(r) else None,
        'end': str(r.index.max().date()) if len(r) else None,
    }


def plot_equity(returns: pd.Series, title: str, save_path: str) -> None:
    equity = (1 + returns.dropna()).cumprod()
    plt.figure(figsize=(12, 6))
    plt.plot(equity.index, equity.values, label=title)
    plt.title(title)
    plt.ylabel('Equity (base=1)')
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(save_path, dpi=300)
    # 不强制 plt.show()，以避免无头环境阻塞


def main():
    cfg = Config()
    os.makedirs(cfg.results_dir, exist_ok=True)

    # 1) 加载与预处理
    daily = load_prices(cfg.price_csv)
    monthly_prices = to_monthly_prices(daily)
    monthly_returns = compute_monthly_returns(monthly_prices)

    # 2) 构建 J&T(1993) 12-2 动量因子
    factor_r12_2 = compute_r12_2_factor(monthly_prices)

    # 3) 构建组合收益 & 分组曲线
    ls, long_only, decile_mean_next, avg_turnover = long_short_portfolio_returns(
        factor_r12_2, monthly_returns, cfg.top_quantile, cfg.bottom_quantile
    )

    # 4) 因子IC
    analyzer = FactorAnalyzer()
    ic_df = analyzer.calculate_ic_series(factor_r12_2, monthly_returns, forward_periods=1)
    ic_col = 'IC_spearman' if cfg.use_spearman_ic else 'IC_pearson'
    ic_stats = analyzer.calculate_ic_statistics(ic_df[ic_col])

    # 5) 绩效指标
    ls_metrics = calc_performance(ls, cfg.periods_per_year)
    long_metrics = calc_performance(long_only, cfg.periods_per_year)

    # 6) 保存结果
    ls.to_csv(os.path.join(cfg.results_dir, 'jt1993_ls_returns.csv'))
    long_only.to_csv(os.path.join(cfg.results_dir, 'jt1993_longtop_returns.csv'))
    pd.DataFrame({'decile_mean_next_month': decile_mean_next}).to_csv(
        os.path.join(cfg.results_dir, 'jt1993_decile_mean_next_month.csv')
    )
    ic_df.to_csv(os.path.join(cfg.results_dir, 'jt1993_ic_series.csv'))

    summary = {
        'paper': {
            'title': 'Returns to Buying Winners and Selling Losers: Implications for Stock Market Efficiency',
            'authors': 'Narasimhan Jegadeesh, Sheridan Titman',
            'year': 1993,
            'url': 'https://www.bauer.uh.edu/rsusmel/phd/jegadeesh-titman93.pdf'
        },
        'universe': {
            'n_tickers': int((monthly_prices.columns.notna()).sum()),
            'start': str(monthly_prices.index.min().date()) if len(monthly_prices.index) else None,
            'end': str(monthly_prices.index.max().date()) if len(monthly_prices.index) else None,
            'note': '使用 data/price_data.csv 列表（可能存在幸存者偏差）'
        },
        'portfolio': {
            'top_quantile': cfg.top_quantile,
            'bottom_quantile': cfg.bottom_quantile,
            'avg_monthly_turnover_top': avg_turnover
        },
        'metrics': {
            'long_short': ls_metrics,
            'long_only_top': long_metrics,
            'ic_stats': ic_stats,
        }
    }
    with open(os.path.join(cfg.results_dir, 'jt1993_summary.json'), 'w', encoding='utf-8') as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    # 7) 画图
    plot_equity(ls, 'J&T(1993) 12-2 Momentum Long-Short', os.path.join(cfg.results_dir, 'jt1993_ls_equity.png'))
    plot_equity(long_only, 'J&T(1993) 12-2 Momentum Long-Only (Top Decile)', os.path.join(cfg.results_dir, 'jt1993_long_equity.png'))

    # IC时序与分布图
    try:
        fig, axes = plt.subplots(2, 1, figsize=(12, 8), sharex=True)
        axes[0].plot(ic_df.index, ic_df['IC_pearson'], label='Pearson IC', alpha=0.7)
        axes[0].plot(ic_df.index, ic_df['IC_spearman'], label='Spearman IC', alpha=0.7)
        axes[0].axhline(0, color='red', linestyle='--', alpha=0.5)
        axes[0].set_title('IC 时间序列')
        axes[0].legend()
        axes[0].grid(True, alpha=0.3)
        axes[1].plot(ic_df.index, ic_df['IC_spearman'].cumsum(), label='Cum Spearman IC', alpha=0.7)
        axes[1].plot(ic_df.index, ic_df['IC_pearson'].cumsum(), label='Cum Pearson IC', alpha=0.7)
        axes[1].set_title('IC 累积值')
        axes[1].legend()
        axes[1].grid(True, alpha=0.3)
        plt.tight_layout()
        plt.savefig(os.path.join(cfg.results_dir, 'jt1993_ic_series.png'), dpi=300)
        # 不强制 show
        plt.close(fig)
    except Exception:
        pass

    # 分位收益条形图
    try:
        dec = decile_mean_next
        fig2, ax = plt.subplots(figsize=(10, 5))
        ax.bar(range(1, len(dec) + 1), dec.values, color='steelblue', edgecolor='black')
        ax.set_xticks(range(1, len(dec) + 1))
        ax.set_xlabel('Decile (1=Low Momentum, 10=High Momentum)')
        ax.set_ylabel('Avg Next-Month Return')
        ax.set_title('Average Next-Month Return by Momentum Decile')
        ax.axhline(0, color='red', linestyle='--', alpha=0.5)
        ax.grid(True, axis='y', alpha=0.3)
        plt.tight_layout()
        plt.savefig(os.path.join(cfg.results_dir, 'jt1993_decile_avg_returns.png'), dpi=300)
        plt.close(fig2)
    except Exception:
        pass

    # 控制台摘要
    print("\nJ&T(1993) 12-2 动量因子复现完成")
    print("- 结果目录:", cfg.results_dir)
    print("- 样本区间:", monthly_prices.index.min().date(), '->', monthly_prices.index.max().date())
    print(f"- 股票数量: {monthly_prices.shape[1]}")
    print("\n[Long-Short 指标]")
    for k, v in ls_metrics.items():
        if isinstance(v, float):
            if 'return' in k or 'cagr' in k or 'drawdown' in k or 'vol' in k:
                print(f"  {k}: {v:.2%}")
            else:
                print(f"  {k}: {v:.4f}")
        else:
            print(f"  {k}: {v}")
    print("\n[Long-Only Top 指标]")
    for k, v in long_metrics.items():
        if isinstance(v, float):
            if 'return' in k or 'cagr' in k or 'drawdown' in k or 'vol' in k:
                print(f"  {k}: {v:.2%}")
            else:
                print(f"  {k}: {v:.4f}")
        else:
            print(f"  {k}: {v}")
    print("\n[IC 统计]")
    for k, v in ic_stats.items():
        print(f"  {k}: {v:.4f}")
    if np.isfinite(avg_turnover):
        print(f"\nTop 组合平均月度换手率: {avg_turnover:.2%}")


if __name__ == "__main__":
    main()
