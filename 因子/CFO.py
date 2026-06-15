import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

# 读取数据
df = pd.read_csv('btc_usdt_1h.csv', index_col='timestamp', parse_dates=True)

# 定义计算CFO的函数
def calculate_cfo(series, period=10):
    """
    计算Chande Forecast Oscillator (CFO)
    
    参数:
    series: 价格序列 (通常是收盘价)
    period: 回归分析使用的周期长度
    
    返回:
    CFO值序列
    """
    cfo_values = np.full(len(series), np.nan)
    
    for i in range(period, len(series)):
        # 获取最近period个周期的数据
        y = series.iloc[i-period:i].values
        # 创建时间特征 (0, 1, 2, ..., period-1)
        X = np.arange(period).reshape(-1, 1)
        
        # 训练线性回归模型
        model = LinearRegression()
        model.fit(X, y)
        
        # 预测下一个值 (period时刻的值)
        predicted_price = model.predict([[period]])[0]
        
        # 获取实际价格
        actual_price = series.iloc[i]
        
        # 计算CFO
        if predicted_price != 0:
            cfo = (actual_price - predicted_price) / predicted_price * 100
        else:
            cfo = 0
            
        cfo_values[i] = cfo
    
    return cfo_values

# 计算CFO (默认使用10周期)
df['CFO'] = calculate_cfo(df['close'], period=10)

# 保存到CSV文件
df.to_csv('btc_1h_with_cfo.csv')