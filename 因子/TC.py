import pandas as pd
import numpy as np
from sklearn.linear_model import LinearRegression
from sklearn.metrics import r2_score

# 加载数据
df = pd.read_csv('btc_usdt_1h.csv', index_col='timestamp', parse_dates=True)

def calculate_r2(data, n):
    r2_values = pd.Series(index=data.index, dtype=float)
   
    # 遍历每个时间点
    for i in range(12*n, len(data)):
        # 当前时间点
        current_time = data.index[i]
        
        # 计算时间窗口
        end_time = current_time - pd.Timedelta(hours=n)
        start_time = current_time - pd.Timedelta(hours=12*n)
        
        # 提取窗口内的数据
        window_data = data.loc[start_time:end_time]
        
        # 检查是否有足够的数据点
        if len(window_data) < 4 * n:
            r2_values.iloc[i] = np.nan
            continue
        prices = window_data['close'].values
        # 时间序号
        time_index = np.arange(1, len(prices) + 1).reshape(-1, 1)
        
        # 线性回归
        model = LinearRegression()
        model.fit(time_index, prices)
        
        # 计算R²
        y_pred = model.predict(time_index)
        r2 = r2_score(prices, y_pred)
        r2_values.iloc[i] = r2

        # 进行线性回归
        model = LinearRegression()
        model.fit(time_index, prices)
        
        # 计算R²
        y_pred = model.predict(time_index)
        r2 = r2_score(prices, y_pred)
        
        # 确保R²是有效值
        if not np.isnan(r2) and not np.isinf(r2):
            r2_values.iloc[i] = r2
    return r2_values

# 尝试不同的n值
n_values = [4, 6, 8, 12]
results = {}

for n in n_values:
    print(f"计算n={n}")
    r2_factor = calculate_r2(df, n)
    results[f"R2_n{n}"] = r2_factor

# r^2添加到df
for col_name, series in results.items():
    df[col_name] = series

df.to_csv('btc_1h_with_r2.csv')