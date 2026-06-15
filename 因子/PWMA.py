import pandas as pd
import numpy as np
import math

# 读取数据
df = pd.read_csv('btc_usdt_1h.csv', index_col='timestamp', parse_dates=True)

# 计算二项式系数（帕斯卡三角形）
def binomial_coefficient(n, k):
    return math.comb(n, k) if hasattr(math, 'comb') else math.factorial(n) // (math.factorial(k) * math.factorial(n - k))

# 计算帕斯卡加权移动平均线 (PWMA)
def calculate_pwma(series, period=7):
    """
    计算帕斯卡加权移动平均线 (PWMA)
    
    参数:
    series: pandas Series，价格数据（通常是收盘价）
    period: int，计算周期
    
    返回:
    pandas Series，PWMA值
    """
    if len(series) < period:
        return pd.Series([np.nan] * len(series), index=series.index)
    
    # 生成帕斯卡权重 (二项式系数)
    weights = [binomial_coefficient(period-1, i) for i in range(period)]
    weights_sum = sum(weights)
    
    # 计算PWMA
    pwma_values = []
    for i in range(len(series)):
        if i < period - 1:
            pwma_values.append(np.nan)
        else:
            window = series.iloc[i-period+1:i+1]
            weighted_sum = sum(window * weights)
            pwma_values.append(weighted_sum / weights_sum)
    
    return pd.Series(pwma_values, index=series.index)

# 计算不同周期的PWMA
periods = [7, 14, 21]  # 可以调整这些周期
for period in periods:
    column_name = f'PWMA_{period}'
    df[column_name] = calculate_pwma(df['close'], period)
    print(f"已计算 {column_name}")

# 保存到CSV
csv_filename = 'btc_1h_with_pwma.csv'
df.to_csv(csv_filename)
print(f"数据已保存到 {csv_filename}")

# 显示数据基本信息
print("\n数据基本信息:")
print(f"数据时间范围: {df.index.min()} 到 {df.index.max()}")
print(f"总数据点数: {len(df)}")
print(f"列名: {list(df.columns)}")