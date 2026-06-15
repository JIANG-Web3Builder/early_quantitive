"""
中证500ETF分钟数据获取脚本
支持使用Tushare和yfinance两种方式获取近10年的分钟级数据
"""

import tushare as ts
import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta
import os
import time

# 设置代理（如果需要）
proxy = "http://127.0.0.1:7897"
os.environ['http_proxy'] = proxy
os.environ['https_proxy'] = proxy

# Tushare API token
TUSHARE_TOKEN = os.getenv("TUSHARE_TOKEN", "")


def get_csi500_minute_data_tushare(save_path='csi500_minute_tushare.csv', freq='1min'):
    """
    使用Tushare获取中证500ETF分钟数据
    注意：Tushare分钟数据需要高级权限，且有调用频率限制
    
    参数:
        save_path: 保存路径
        freq: 频率 '1min'或'5min'等
    
    常见的中证500ETF代码：
    - 510500.SH (南方中证500ETF)
    - 159922.SZ (嘉实中证500ETF)
    """
    try:
        # 初始化Tushare
        pro = ts.pro_api(TUSHARE_TOKEN)
        
        # 计算时间范围（近10年）
        end_date = datetime.now()
        start_date = end_date - timedelta(days=365*10)
        
        print(f"正在使用Tushare获取分钟数据...")
        print(f"时间范围: {start_date.strftime('%Y%m%d')} 至 {end_date.strftime('%Y%m%d')}")
        print(f"频率: {freq}")
        print("⚠️  注意：Tushare分钟数据需要高级权限，且有调用频率限制")
        print("建议：分批获取数据，避免超出API限制\n")
        
        all_data = []
        current_date = start_date
        
        # 分批获取数据（每次获取一个月）
        while current_date < end_date:
            batch_end = min(current_date + timedelta(days=30), end_date)
            
            print(f"获取 {current_date.strftime('%Y-%m-%d')} 至 {batch_end.strftime('%Y-%m-%d')} 的数据...")
            
            try:
                # 使用pro_bar获取分钟数据
                df_batch = ts.pro_bar(
                    ts_code='510500.SH',
                    start_date=current_date.strftime('%Y%m%d'),
                    end_date=batch_end.strftime('%Y%m%d'),
                    freq=freq,
                    asset='E',  # E表示ETF
                    adj='qfq'   # 前复权
                )
                
                if df_batch is not None and not df_batch.empty:
                    all_data.append(df_batch)
                    print(f"  ✓ 获取 {len(df_batch)} 条数据")
                else:
                    print(f"  ⚠️  该时间段无数据")
                
                # API调用延迟，避免超限
                time.sleep(0.5)
                
            except Exception as e:
                print(f"  ✗ 获取失败: {str(e)}")
            
            current_date = batch_end
        
        if not all_data:
            print("✗ 未获取到任何数据")
            return None
        
        # 合并所有数据
        df = pd.concat(all_data, ignore_index=True)
        df['trade_time'] = pd.to_datetime(df['trade_time'])
        df = df.sort_values('trade_time')
        
        # 保存数据
        df.to_csv(save_path, index=False, encoding='utf-8-sig')
        
        print(f"\n✓ 数据获取成功！")
        print(f"  数据条数: {len(df)}")
        print(f"  时间范围: {df['trade_time'].min()} 至 {df['trade_time'].max()}")
        print(f"  保存路径: {save_path}")
        print(f"\n数据预览:")
        print(df.head(10))
        
        return df
        
    except Exception as e:
        print(f"✗ Tushare获取分钟数据失败: {str(e)}")
        print("提示：可能需要Tushare高级权限才能获取分钟数据")
        return None


def get_csi500_minute_data_yfinance(save_path='csi500_minute_yfinance.csv', interval='1m', period_days=60):
    """
    使用yfinance获取中证500ETF分钟数据
    
    注意：yfinance对分钟数据有时间限制
    - 1分钟数据：最多7天
    - 5分钟数据：最多60天
    - 15分钟数据：最多60天
    - 30分钟数据：最多60天
    - 1小时数据：最多730天
    
    参数:
        save_path: 保存路径
        interval: 时间间隔 '1m', '5m', '15m', '30m', '1h'
        period_days: 获取天数（根据interval自动调整）
    
    Yahoo Finance中证500相关代码：
    - 510500.SS (南方中证500ETF - 上交所)
    - 000905.SS (中证500指数)
    """
    try:
        # 根据interval调整最大天数限制
        max_days = {
            '1m': 7,
            '2m': 60,
            '5m': 60,
            '15m': 60,
            '30m': 60,
            '60m': 730,
            '1h': 730
        }
        
        actual_days = min(period_days, max_days.get(interval, 60))
        
        print(f"正在使用yfinance获取分钟数据...")
        print(f"时间间隔: {interval}")
        print(f"获取天数: {actual_days}天 (yfinance限制: {max_days.get(interval, 60)}天)")
        print(f"⚠️  注意：yfinance对分钟数据有时间限制，无法获取完整10年数据")
        print(f"建议：使用较大时间间隔(如1h)或使用Tushare获取更长历史数据\n")
        
        # 尝试获取南方中证500ETF
        ticker = "510500.SS"
        print(f"正在下载 {ticker} 的数据...")
        
        df = yf.download(
            ticker,
            period=f"{actual_days}d",
            interval=interval,
            progress=True
        )
        
        if df.empty:
            print(f"{ticker}无数据，尝试中证500指数...")
            ticker = "000905.SS"
            df = yf.download(
                ticker,
                period=f"{actual_days}d",
                interval=interval,
                progress=True
            )
        
        if df.empty:
            print("✗ 两个ticker都无法获取数据")
            return None
        
        # 重置索引，使日期时间成为列
        df.reset_index(inplace=True)
        
        # 保存数据
        df.to_csv(save_path, index=False, encoding='utf-8-sig')
        
        print(f"\n✓ 数据获取成功！")
        print(f"  数据条数: {len(df)}")
        print(f"  时间范围: {df['Datetime'].min()} 至 {df['Datetime'].max()}")
        print(f"  保存路径: {save_path}")
        print(f"\n数据预览:")
        print(df.head(10))
        
        return df
        
    except Exception as e:
        print(f"✗ yfinance获取分钟数据失败: {str(e)}")
        return None


def main():
    """主函数：尝试两种方式获取分钟数据"""
    print("="*70)
    print("中证500ETF分钟数据获取工具")
    print("="*70)
    
    # 方法1：使用Tushare获取1分钟数据（需要高级权限）
    print("\n【方法1】使用Tushare获取1分钟数据（近10年）")
    print("-"*70)
    print("⚠️  需要Tushare高级权限，如果失败请使用yfinance方法\n")
    df_tushare = get_csi500_minute_data_tushare('csi500_1min_tushare.csv', freq='1min')
    
    # 方法2：使用yfinance获取1小时数据（最多730天）
    print("\n" + "="*70)
    print("【方法2】使用yfinance获取1小时数据（最多730天）")
    print("-"*70)
    df_yfinance_1h = get_csi500_minute_data_yfinance(
        'csi500_1h_yfinance.csv', 
        interval='1h', 
        period_days=730
    )
    
    # 方法3：使用yfinance获取5分钟数据（最多60天）
    print("\n" + "="*70)
    print("【方法3】使用yfinance获取5分钟数据（最多60天）")
    print("-"*70)
    df_yfinance_5m = get_csi500_minute_data_yfinance(
        'csi500_5min_yfinance.csv', 
        interval='5m', 
        period_days=60
    )
    
    # 总结
    print("\n" + "="*70)
    print("数据获取完成！")
    print("="*70)
    
    if df_tushare is not None:
        print(f"✓ Tushare 1分钟数据: csi500_1min_tushare.csv ({len(df_tushare)}条)")
    else:
        print("✗ Tushare 1分钟数据获取失败（可能需要高级权限）")
    
    if df_yfinance_1h is not None:
        print(f"✓ yfinance 1小时数据: csi500_1h_yfinance.csv ({len(df_yfinance_1h)}条)")
    else:
        print("✗ yfinance 1小时数据获取失败")
    
    if df_yfinance_5m is not None:
        print(f"✓ yfinance 5分钟数据: csi500_5min_yfinance.csv ({len(df_yfinance_5m)}条)")
    else:
        print("✗ yfinance 5分钟数据获取失败")
    
    print("\n" + "="*70)
    print("使用建议：")
    print("- 如有Tushare高级权限，优先使用Tushare获取完整历史分钟数据")
    print("- yfinance适合获取近期数据，1小时级别可获取约2年数据")
    print("- 如需完整10年分钟数据，建议使用Tushare或专业数据服务")
    print("="*70)


if __name__ == "__main__":
    main()
