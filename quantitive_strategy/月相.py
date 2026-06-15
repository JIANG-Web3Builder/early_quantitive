import numpy as np
import pandas as pd
import math
from datetime import datetime, timedelta
import matplotlib.pyplot as plt
import warnings

warnings.filterwarnings("ignore", category=RuntimeWarning)

def dayofyear(dt):
    _year = dt.year
    leapYear = (_year % 400 == 0) or (_year % 4 == 0 and _year % 100 != 0)
    dayCount = [31, 29 if leapYear else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    timeMonth = dt.month
    dayofyear_val = 0
    if timeMonth > 1:
        for i in range(timeMonth - 1):
            dayofyear_val += dayCount[i]
    return dayofyear_val + dt.day

def getUNIXTimeFromJD(julianDay):
    z = math.floor(julianDay + 0.5)
    f = (julianDay + 0.5) % 1
    alpha = math.floor((z - 1867216.25) / 36524.25)
    a = z if z < 2299161 else (z + 1 + alpha - math.floor(alpha / 4.0))
    b = a + 1524
    c = math.floor((b - 122.1) / 365.25)
    d = math.floor(365.25 * c)
    e = math.floor((b - d) / 30.6001)
    dayFloat = b - d - math.floor(30.6001 * e) + f
    _day = int(dayFloat)
    _month = int(e - 1) if e < 13.5 else int(e - 13)
    _year = int(c - 4716) if _month > 2.5 else int(c - 4715)
    secondTotal = int((dayFloat % 1) * 60 * 60 * 24)
    _hour = secondTotal // (60 * 60)
    _minute = (secondTotal - (_hour * 60 * 60)) // 60
    _second = secondTotal % 60
    return pd.Timestamp(year=_year, month=_month, day=_day, hour=_hour, minute=_minute, second=_second)

def getLastNewMoon(dt):
    _year = dt.year
    dayOfYear = dayofyear(dt)
    k = (dayOfYear / 364.25 + _year - 1900) * 12.3685
    if (k % 1.0) < 0.5:
        k = math.floor(k)
        moonPhase = 1  # New moon (waxing starts)
    else:
        k = math.floor(k) + 0.5
        moonPhase = -1  # Full moon (waning starts)

    while True:
        t = k / 1236.85
        anomalySun = math.radians(359.2242 + (29.10535608 * k) - (0.0000333 * t**2) - (0.00000347 * t**3))
        anomalyMoon = math.radians(306.0253 + (385.81691806 * k) + (0.0107306 * t**2) + (0.00001236 * t**3))
        f = math.radians(21.2964 + (390.67050646 * k) - (0.0016528 * t**2) - (0.00000239 * t**3))
        dev = (0.1734 - (0.000393 * t)) * math.sin(anomalySun)
        dev += 0.0021 * math.sin(2 * anomalySun)
        dev -= 0.4068 * math.sin(anomalyMoon)
        dev += 0.0161 * math.sin(2 * anomalyMoon)
        dev -= 0.0004 * math.sin(3 * anomalyMoon)
        dev += 0.0104 * math.sin(2 * f)
        dev -= 0.0051 * math.sin(anomalySun + anomalyMoon)
        dev -= 0.0074 * math.sin(anomalySun - anomalyMoon)
        dev += 0.0004 * math.sin(2 * f + anomalySun)
        dev -= 0.0004 * math.sin(2 * f - anomalySun)
        dev -= 0.0006 * math.sin(2 * f + anomalyMoon)
        dev += 0.0010 * math.sin(2 * f - anomalyMoon)
        dev += 0.0005 * math.sin(anomalySun + 2 * anomalyMoon)
        julianDate = 2415020.75933 + (29.53058868 * k) + (0.0001178 * t**2) - (0.000000155 * t**3)
        julianDate += (0.00033 * math.sin(math.radians(166.56) + (math.radians(132.87) * t) - (math.radians(0.009173) * t**2))) + dev
        phase_time = getUNIXTimeFromJD(julianDate)
        if phase_time <= dt:
            return moonPhase, phase_time
        k -= 0.5
        moonPhase = -moonPhase

def add_moon_phases(df):
    moon_phases_adjusted = []
    moon_types = []
    prev_phase_time = None
    prev_moon_phase_adjusted = None
    for idx, row in df.iterrows():
        dt = idx  # using timestamp as open time
        moon_phase, phase_time = getLastNewMoon(dt)
        is_change = prev_phase_time is None or phase_time != prev_phase_time
        if is_change or prev_moon_phase_adjusted is None:
            moon_phase_adjusted = moon_phase
        else:
            moon_phase_adjusted = prev_moon_phase_adjusted
        moon_type = moon_phase if is_change else np.nan
        moon_phases_adjusted.append(moon_phase_adjusted)
        moon_types.append(moon_type)
        prev_phase_time = phase_time
        prev_moon_phase_adjusted = moon_phase_adjusted
    df['moon_phase'] = moon_phases_adjusted
    df['moon_type'] = moon_types
    return df

def backtest_moon_strategy(df, initial_capital=10000, fee_rate=0.00075, slippage=0.001, leverage=1, strategy_type='long'):
    df = add_moon_phases(df)
    position = 0  # Positive for long qty, negative for short qty
    capital = initial_capital
    trades = []
    equity = []
    entry_price = 0

    for idx, row in df.iterrows():
        price = row['close']
        if not np.isnan(row['moon_type']):
            moon_type = row['moon_type']
            if strategy_type == 'long':
                if moon_type == 1:  # New Moon, open long
                    if position <= 0:
                        if position < 0:
                            # Close short first
                            effective_price = price * (1 + slippage)  # Buy to close: higher price
                            qty = -position  # Positive qty
                            pnl = qty * (entry_price - effective_price)
                            capital += pnl - (qty * effective_price * fee_rate)
                            trades.append({'time': idx, 'action': 'close short', 'price': effective_price, 'pnl': pnl})
                            position = 0
                        # Open long
                        effective_price = price * (1 + slippage)  # Buy: higher price
                        position_size = (capital * leverage) / effective_price
                        capital -= (position_size * effective_price * fee_rate)
                        position = position_size
                        entry_price = effective_price
                        trades.append({'time': idx, 'action': 'open long', 'price': effective_price})
                elif moon_type == -1:  # Full Moon, close long
                    if position > 0:
                        effective_price = price * (1 - slippage)  # Sell: lower price
                        pnl = position * (effective_price - entry_price)
                        capital += pnl - (position * effective_price * fee_rate)
                        trades.append({'time': idx, 'action': 'close long', 'price': effective_price, 'pnl': pnl})
                        position = 0
            elif strategy_type == 'short':
                if moon_type == -1:  # Full Moon, open short
                    if position >= 0:
                        if position > 0:
                            # Close long first
                            effective_price = price * (1 - slippage)  # Sell to close: lower price
                            pnl = position * (effective_price - entry_price)
                            capital += pnl - (position * effective_price * fee_rate)
                            trades.append({'time': idx, 'action': 'close long', 'price': effective_price, 'pnl': pnl})
                            position = 0
                        # Open short
                        effective_price = price * (1 - slippage)  # Sell: lower price
                        position_size = (capital * leverage) / effective_price
                        capital -= (position_size * effective_price * fee_rate)
                        position = -position_size
                        entry_price = effective_price
                        trades.append({'time': idx, 'action': 'open short', 'price': effective_price})
                elif moon_type == 1:  # New Moon, close short
                    if position < 0:
                        effective_price = price * (1 + slippage)  # Buy to close: higher price
                        qty = -position  # Positive qty
                        pnl = qty * (entry_price - effective_price)
                        capital += pnl - (qty * effective_price * fee_rate)
                        trades.append({'time': idx, 'action': 'close short', 'price': effective_price, 'pnl': pnl})
                        position = 0
        # Calculate current equity (balance + unrealized PNL)
        if position > 0:
            unrealized_pnl = position * (price - entry_price)
            current_equity = capital + unrealized_pnl
        elif position < 0:
            qty = -position
            unrealized_pnl = qty * (entry_price - price)
            current_equity = capital + unrealized_pnl
        else:
            current_equity = capital
        equity.append({'time': idx, 'equity': current_equity})

    # Final close if holding
    if len(df) > 0:
        final_price = df.iloc[-1]['close']
        if position > 0:
            effective_price = final_price * (1 - slippage)
            pnl = position * (effective_price - entry_price)
            capital += pnl - (position * effective_price * fee_rate)
            trades.append({'time': df.index[-1], 'action': 'close long (final)', 'price': effective_price, 'pnl': pnl})
        elif position < 0:
            effective_price = final_price * (1 + slippage)
            qty = -position
            pnl = qty * (entry_price - effective_price)
            capital += pnl - (qty * effective_price * fee_rate)
            trades.append({'time': df.index[-1], 'action': 'close short (final)', 'price': effective_price, 'pnl': pnl})

    final_equity = capital
    total_return = (final_equity - initial_capital) / initial_capital * 100 if initial_capital > 0 else 0
    num_trades = len(trades)
    print(f"Strategy Type: {strategy_type}")
    print(f"Initial Capital: ${initial_capital}")
    print(f"Final Capital: ${final_equity:.2f}")
    print(f"Total Return: {total_return:.2f}%")
    print(f"Number of Trades: {num_trades}")

    # Save trades and equity
    pd.DataFrame(trades).to_csv(f'trades_{strategy_type}.csv', index=False)
    equity_df = pd.DataFrame(equity)
    equity_df['equity'] = equity_df['equity'].clip(lower=-np.inf, upper=np.inf)  # No effect, but to ensure finite
    equity_df.to_csv(f'equity_{strategy_type}.csv', index=False)

    # Plot equity curve
    plt.figure(figsize=(12, 6))
    plt.plot(equity_df['time'], equity_df['equity'])
    plt.title(f'{strategy_type.capitalize()} Strategy Equity Curve')
    plt.xlabel('Time')
    plt.ylabel('Equity ($)')
    plt.grid(True)
    plt.savefig(f'equity_curve_{strategy_type}.png')
    plt.show()
    plt.close()

# Load data
df = pd.read_csv('btc_usdt_4h.csv', parse_dates=['timestamp'], index_col='timestamp')

# Run backtests
backtest_moon_strategy(df, fee_rate=0.00075, slippage=0.001, leverage=1, strategy_type='long')
backtest_moon_strategy(df, fee_rate=0.00075, slippage=0.001, leverage=1, strategy_type='short')

