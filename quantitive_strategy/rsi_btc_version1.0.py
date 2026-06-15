import os
import pandas as pd
import numpy as np
from binance.client import Client
import matplotlib.pyplot as plt

api_key = os.getenv("BINANCE_API_KEY", "")
api_secret = os.getenv("BINANCE_API_SECRET", "")

client = Client(api_key, api_secret)

# 获取历史 K 线数据
def get_historical_klines(symbol, interval, start_str, end_str):
    klines = client.get_historical_klines(symbol, interval, start_str, end_str)
    df = pd.DataFrame(klines, columns=[
        'timestamp', 'open', 'high', 'low', 'close', 'volume',
        'close_time', 'quote_asset_volume', 'number_of_trades',
        'taker_buy_base_asset_volume', 'taker_buy_quote_asset_volume', 'ignore'
    ])
    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
    df.set_index('timestamp', inplace=True)
    df = df[['open', 'high', 'low', 'close', 'volume']].astype(float)
    return df

# 计算 RSI 指标
def calculate_rsi(series, period=14):
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.rolling(window=period).mean()
    avg_loss = loss.rolling(window=period).mean()
    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))
    return rsi

# 回测策略
def backtest_strategy(df, rsi_period=14, rsi_low=20, rsi_high=80,
                      position_pct=0.3, leverage=10, stop_loss_pct=0.2,
                      slippage_pct=0.001, fee_pct=0.0005):
    df['rsi'] = calculate_rsi(df['close'], period=rsi_period)
    df.dropna(inplace=True)

    initial_balance = 10000
    balance = initial_balance
    position = 0
    entry_price = 0
    equity_curve = []

    acc=0
    for i in range(len(df)):
        price = df['close'].iloc[i]
        rsi_val = df['rsi'].iloc[i]
        equity = balance + position * (price - entry_price) * leverage
        equity_curve.append(equity)

        # === 平仓逻辑（止损或反转信号） ===
        if position != 0:
            # 考虑滑点和平仓费用
            exit_price = price * (1 - slippage_pct * np.sign(position))
            unrealized_pnl_pct = (exit_price - entry_price) / entry_price * leverage * np.sign(position)

            # 止损或反转
            if unrealized_pnl_pct <= -stop_loss_pct or \
               (position > 0 and rsi_val > 5) or (position < 0 and rsi_val < 45):
                trade_value = abs(position * exit_price)
                fee = trade_value * fee_pct

                balance = equity - fee
                position = 0
                entry_price = 0
                acc += 1

        # === 开仓逻辑 ===
        if position == 0:
            if rsi_val < rsi_low:
                entry_price = price * (1 + slippage_pct)
                position = position_pct * balance / entry_price
                trade_value = abs(position * entry_price)
                fee = trade_value * fee_pct
                balance -= fee
            elif rsi_val > rsi_high:
                entry_price = price * (1 - slippage_pct)
                position = -position_pct * balance / entry_price
                trade_value = abs(position * entry_price)
                fee = trade_value * fee_pct
                balance -= fee
    print("平仓次数：", acc)
    return equity_curve 
    


# 计算最大收益和最大回撤
def calculate_max_drawdown_and_profit(equity_curve):
    equity_array = np.array(equity_curve)
    max_profit = (equity_array.max() - equity_array[0]) / equity_array[0]
    rolling_max = np.maximum.accumulate(equity_array)
    drawdowns = (equity_array - rolling_max) / rolling_max
    max_drawdown = drawdowns.min()
    return max_profit, max_drawdown

# 主函数
def main():
    # 获取历史数据
    df = get_historical_klines("BTCUSDT", Client.KLINE_INTERVAL_15MINUTE, "1 Jan, 2024", "12 May 2025")

    # 回测策略
    equity_curve = backtest_strategy(df)

    # 计算统计指标
    final_equity = equity_curve[-1]
    max_profit, max_drawdown = calculate_max_drawdown_and_profit(equity_curve)

    # 输出结果
    print(f"初始资金: $10000")
    print(f"最终资金: ${final_equity:.2f}")
    print(f"收益率: {(final_equity / 10000 - 1) * 100:.2f}%")
    print(f"最大收益: ${max_profit* 100:.2f}%")
    print(f"最大回撤: {max_drawdown * 100:.2f}%")

    # 可视化
    time_index = df.index[-len(equity_curve):]
    plt.plot(time_index, equity_curve)
    plt.title("Equity Curve")
    plt.xlabel("Time")
    plt.ylabel("Equity ($)")
    plt.xticks(rotation=45)
    plt.tight_layout()
    plt.grid(True)
    plt.show()

if __name__ == "__main__":
    main()
