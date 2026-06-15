"""
LPPL泡沫预测模型 - 比特币价格高点预测
Log-Periodic Power Law Model for Bitcoin Price Peak Prediction

模型原理：
LPPL模型通过识别价格的超指数增长和对数周期振荡来预测泡沫崩溃时间点
公式: ln(p(t)) = A + B*(tc-t)^m + C*(tc-t)^m*cos(w*ln(tc-t) + phi)
"""

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.optimize import differential_evolution
import warnings
from datetime import datetime, timedelta

warnings.filterwarnings('ignore')
plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei']
plt.rcParams['axes.unicode_minus'] = False


class LPPLBubbleDetector:
    """LPPL泡沫检测器 - 预测BTC价格高点"""
    
    def __init__(self):
        self.data = None
        self.params = None
        self.tc_date = None
        self.metrics = {}
        
    def load_real_data(self, filepath='data/BTCUSDT_1h.csv', days=None, resample='D'):
        """加载真实BTC数据
        
        参数:
            filepath: 数据文件路径 (支持 BTCUSDT_1h.csv, BTCUSDT_4h.csv 等)
            days: 加载最近多少天的数据 (None表示全部)
            resample: 重采样频率 ('D'=日线, 'H'=小时, '4H'=4小时)
        """
        print(f"📊 加载真实BTC数据: {filepath}")
        
        # 读取数据
        df = pd.read_csv(filepath)
        df['open_time'] = pd.to_datetime(df['open_time'])
        df.set_index('open_time', inplace=True)
        
        # 选择时间范围
        if days is not None:
            cutoff_date = df.index.max() - pd.Timedelta(days=days)
            df = df[df.index >= cutoff_date]
        
        # 重采样（如果需要）
        if resample:
            df = df.resample(resample).agg({
                'open': 'first',
                'high': 'max',
                'low': 'min',
                'close': 'last',
                'volume': 'sum'
            }).dropna()
        
        # 使用收盘价
        self.data = pd.DataFrame({'price': df['close']})
        
        print(f"✓ 数据加载完成:")
        print(f"   时间范围: {self.data.index[0].strftime('%Y-%m-%d')} 至 {self.data.index[-1].strftime('%Y-%m-%d')}")
        print(f"   数据点数: {len(self.data)}")
        print(f"   当前价格: ${self.data['price'].iloc[-1]:,.2f}")
        print(f"   价格范围: ${self.data['price'].min():,.2f} - ${self.data['price'].max():,.2f}")
        
        return self.data
    
    def generate_data(self, days=365):
        """生成模拟泡沫数据（用于测试）"""
        print(f"📊 生成{days}天的模拟BTC泡沫数据...")
        dates = pd.date_range(end=datetime.now(), periods=days, freq='D')
        t = np.arange(days)
        
        # 模拟参数
        base = 40000
        tc_sim = days + 60
        m_sim = 0.32
        w_sim = 9.0
        
        # 计算价格
        dt = tc_sim - t
        trend = base * (1 + 0.9 * (1 - (dt/tc_sim)**m_sim))
        osc = base * 0.18 * (1 - (dt/tc_sim)**m_sim) * np.cos(w_sim * np.log(dt + 1))
        noise = np.random.normal(0, base * 0.025, days)
        prices = trend + osc + noise
        
        self.data = pd.DataFrame({'price': prices}, index=dates)
        print(f"✓ 数据生成完成: ${prices[-1]:,.0f} (最新价格)")
        return self.data
    
    def lppl_price(self, t, A, B, C, tc, m, w, phi):
        """LPPL核心函数"""
        tc = max(tc, np.max(t) + 0.5)
        dt = np.maximum(tc - t, 1e-10)
        
        try:
            power = B * np.power(dt, m)
            osc = C * np.power(dt, m) * np.cos(w * np.log(dt) + phi)
            log_p = A + power + osc
            return np.exp(np.clip(log_p, -20, 20))
        except:
            return np.ones_like(t) * np.nan
    
    def loss_function(self, params, t, prices):
        """优化损失函数"""
        predicted = self.lppl_price(t, *params)
        valid = ~(np.isnan(predicted) | (predicted <= 0))
        
        if np.sum(valid) < len(prices) * 0.5:
            return 1e10
        
        error = np.mean((np.log(prices[valid]) - np.log(predicted[valid]))**2)
        
        # 参数约束
        A, B, C, tc, m, w, phi = params
        penalty = 0
        if m < 0.01 or m > 0.99: penalty += 1000
        if w < 5 or w > 15: penalty += 100
        
        return error + penalty
    
    def fit(self, iterations=1000):
        """拟合LPPL模型"""
        if self.data is None:
            print("❌ 请先生成或加载数据！")
            return None
        
        print(f"\n🔬 拟合LPPL模型（迭代{iterations}次）...")
        prices = self.data['price'].values
        t = np.arange(len(prices), dtype=float)
        
        # 参数边界
        log_p = np.log(prices)
        bounds = [
            (np.mean(log_p) - 2*np.std(log_p), np.mean(log_p) + 2*np.std(log_p)),  # A
            (-3, 0),           # B
            (-1.5, 1.5),       # C
            (len(prices)*0.9, len(prices)*2.5),  # tc
            (0.01, 0.99),      # m
            (5, 15),           # w
            (0, 2*np.pi)       # phi
        ]
        
        # 优化
        result = differential_evolution(
            self.loss_function,
            bounds,
            args=(t, prices),
            maxiter=iterations,
            popsize=12,
            seed=42,
            workers=1
        )
        
        self.params = result.x
        A, B, C, tc, m, w, phi = self.params
        self.tc_date = self.data.index[0] + pd.Timedelta(days=tc)
        
        # 评估
        pred = self.lppl_price(t, *self.params)
        valid = ~np.isnan(pred)
        r2 = 1 - np.sum((prices[valid] - pred[valid])**2) / np.sum((prices[valid] - np.mean(prices[valid]))**2)
        
        self.metrics = {'r_squared': r2, 'mse': result.fun}
        
        print(f"✅ 拟合完成！R² = {r2:.4f}")
        return self.params
    
    def predict(self):
        """预测崩盘信息"""
        if self.params is None:
            return None
        
        A, B, C, tc, m, w, phi = self.params
        peak_price = self.lppl_price(np.array([tc-0.1]), *self.params)[0]
        days = (self.tc_date - datetime.now()).days
        
        # 泡沫强度
        if m < 0.25:
            intensity = "极强 🔴"
        elif m < 0.35:
            intensity = "强 🟠"
        elif m < 0.50:
            intensity = "中等 🟡"
        else:
            intensity = "弱 🟢"
        
        return {
            'crash_date': self.tc_date,
            'peak_price': peak_price,
            'days_to_crash': days,
            'bubble_intensity': intensity,
            'm': m,
            'w': w,
            'r2': self.metrics['r_squared']
        }
    
    def plot(self, forecast_days=90):
        """可视化预测结果"""
        if self.params is None:
            print("❌ 请先拟合模型！")
            return
        
        prices = self.data['price'].values
        dates = self.data.index
        t_hist = np.arange(len(prices), dtype=float)
        
        # 拟合和预测
        fitted = self.lppl_price(t_hist, *self.params)
        t_future = np.arange(len(prices), len(prices) + forecast_days, dtype=float)
        future_prices = self.lppl_price(t_future, *self.params)
        future_dates = pd.date_range(dates[-1] + timedelta(days=1), periods=forecast_days)
        
        # 绘图
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(15, 10))
        
        # 主图
        ax1.plot(dates, prices, 'b-', linewidth=2, label='实际价格', alpha=0.7)
        ax1.plot(dates, fitted, 'r--', linewidth=2, label='LPPL拟合')
        ax1.plot(future_dates, future_prices, 'g--', linewidth=2, label='未来预测', alpha=0.7)
        
        # 崩盘点
        info = self.predict()
        if info and abs(info['days_to_crash']) < 365:
            ax1.axvline(info['crash_date'], color='red', linestyle=':', linewidth=3, label='预测崩盘点')
            ax1.scatter([info['crash_date']], [info['peak_price']], color='red', s=200, marker='X', zorder=5)
            ax1.text(info['crash_date'], info['peak_price'], 
                    f"\n崩盘预测\n{info['crash_date'].strftime('%Y-%m-%d')}\n${info['peak_price']:,.0f}",
                    fontsize=11, ha='center', bbox=dict(boxstyle='round', facecolor='yellow', alpha=0.8))
        
        ax1.set_ylabel('价格 (USD)', fontsize=12)
        ax1.set_title('LPPL模型 - BTC泡沫预测', fontsize=16, fontweight='bold')
        ax1.legend(fontsize=11)
        ax1.grid(True, alpha=0.3)
        ax1.set_yscale('log')
        
        # 信息框
        info_text = f"R² = {self.metrics['r_squared']:.3f}\n"
        info_text += f"m = {self.params[4]:.3f} (泡沫指数)\n"
        info_text += f"w = {self.params[5]:.2f} (振荡频率)"
        ax1.text(0.02, 0.98, info_text, transform=ax1.transAxes, va='top',
                bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.8))
        
        # 残差图
        valid = ~np.isnan(fitted)
        residuals = (prices[valid] - fitted[valid]) / prices[valid] * 100
        ax2.plot(dates[valid], residuals, 'purple', alpha=0.6)
        ax2.axhline(0, color='black', linestyle='--')
        ax2.fill_between(dates[valid], residuals, alpha=0.3, color='purple')
        ax2.set_ylabel('残差 (%)')
        ax2.set_title('模型残差')
        ax2.grid(True, alpha=0.3)
        
        plt.tight_layout()
        plt.savefig('btc_lppl_prediction.png', dpi=300, bbox_inches='tight')
        print("✓ 图表已保存: btc_lppl_prediction.png")
        plt.show()
    
    def report(self):
        """打印分析报告"""
        if self.params is None:
            print("❌ 请先拟合模型！")
            return
        
        info = self.predict()
        A, B, C, tc, m, w, phi = self.params
        
        print("\n" + "="*80)
        print("🚀 LPPL泡沫分析报告 - BTC价格预测")
        print("="*80)
        
        print(f"\n📊 数据概况:")
        print(f"   周期: {self.data.index[0].strftime('%Y-%m-%d')} 至 {self.data.index[-1].strftime('%Y-%m-%d')}")
        print(f"   当前价格: ${self.data['price'].iloc[-1]:,.2f}")
        print(f"   涨幅: {((self.data['price'].iloc[-1]/self.data['price'].iloc[0])-1)*100:+.1f}%")
        
        print(f"\n🔧 模型参数:")
        print(f"   m (泡沫指数): {m:.4f} {'← 强泡沫' if m < 0.35 else ''}")
        print(f"   w (振荡频率): {w:.4f} {'← 典型范围' if 6<=w<=13 else ''}")
        print(f"   tc (临界点): {tc:.1f} 天")
        
        print(f"\n📈 模型质量:")
        print(f"   R² = {info['r2']:.4f} {'🟢 优秀' if info['r2']>0.8 else '🟡 良好' if info['r2']>0.6 else '🔴 一般'}")
        
        print(f"\n💥 崩盘预测:")
        print(f"   预测日期: {info['crash_date'].strftime('%Y年%m月%d日')}")
        print(f"   预测高点: ${info['peak_price']:,.2f}")
        print(f"   距今: {info['days_to_crash']} 天")
        print(f"   泡沫强度: {info['bubble_intensity']}")
        
        print(f"\n⚠️ 风险评估:")
        if m < 0.25 and info['days_to_crash'] < 30 and info['days_to_crash'] > 0:
            print("   🔴 极高风险：强泡沫+崩盘临近！建议：立即止盈")
        elif m < 0.35 and info['days_to_crash'] < 60:
            print("   🟠 高风险：中等泡沫。建议：减仓观望")
        elif m < 0.50:
            print("   🟡 中等风险：存在泡沫。建议：谨慎操作")
        else:
            print("   🟢 低风险：暂无明显泡沫。建议：正常持有")
        
        print("\n" + "="*80)
        print("📋 说明: LPPL是概率模型，仅供参考，不构成投资建议")
        print("="*80 + "\n")


def compare_timeframes(filepath='data/BTCUSDT_1h.csv', iterations=500):
    """比较不同时间级别和时间区间的LPPL模型效果
    
    这个函数帮助你找到最佳的参数组合
    """
    print("\n" + "="*90)
    print("🔬 LPPL模型参数对比测试 - 寻找最佳时间级别和区间")
    print("="*90)
    
    # 测试配置
    test_configs = [
        # (days, resample, 描述)
        (180, 'D', '半年-日线'),
        (365, 'D', '1年-日线'),
        (540, 'D', '1.5年-日线'),
        (90, '4H', '3个月-4小时'),
        (180, '4H', '半年-4小时'),
        (60, 'H', '2个月-小时'),
        (120, 'H', '4个月-小时'),
    ]
    
    results = []
    
    for days, resample, desc in test_configs:
        print(f"\n{'='*90}")
        print(f"📊 测试配置: {desc} (days={days}, resample='{resample}')")
        print(f"{'='*90}")
        
        try:
            detector = LPPLBubbleDetector()
            detector.load_real_data(filepath, days=days, resample=resample)
            
            # 检查数据点数量
            if len(detector.data) < 50:
                print(f"⚠️  数据点太少({len(detector.data)}个)，跳过此配置")
                continue
            
            detector.fit(iterations=iterations)
            info = detector.predict()
            
            if info:
                results.append({
                    'config': desc,
                    'days': days,
                    'resample': resample,
                    'data_points': len(detector.data),
                    'r2': info['r2'],
                    'm': info['m'],
                    'w': info['w'],
                    'crash_date': info['crash_date'],
                    'days_to_crash': info['days_to_crash'],
                    'bubble_intensity': info['bubble_intensity'],
                    'peak_price': info['peak_price']
                })
                
                print(f"✅ R²={info['r2']:.3f}, m={info['m']:.3f}, 预测崩盘: {info['days_to_crash']}天后")
        
        except Exception as e:
            print(f"❌ 测试失败: {str(e)}")
            continue
    
    # 汇总结果
    print("\n\n" + "="*90)
    print("📊 测试结果汇总与建议")
    print("="*90)
    
    if not results:
        print("❌ 所有测试均失败")
        return None
    
    # 按R²排序
    results_sorted = sorted(results, key=lambda x: x['r2'], reverse=True)
    
    print("\n🏆 按拟合质量排名 (R²越高越好):")
    print(f"{'排名':<6}{'配置':<15}{'数据点':<10}{'R²':<10}{'m值':<10}{'预测时间':<15}{'泡沫强度':<10}")
    print("-"*90)
    
    for i, r in enumerate(results_sorted, 1):
        print(f"{i:<6}{r['config']:<15}{r['data_points']:<10}{r['r2']:<10.3f}"
              f"{r['m']:<10.3f}{r['days_to_crash']:>4}天后{'':<7}{r['bubble_intensity']:<10}")
    
    # 给出建议
    best = results_sorted[0]
    print("\n" + "="*90)
    print("💡 专业建议")
    print("="*90)
    
    print(f"\n🎯 最佳配置: {best['config']}")
    print(f"   - 时间跨度: {best['days']}天")
    print(f"   - 时间级别: {best['resample']}")
    print(f"   - 拟合质量: R²={best['r2']:.3f}")
    print(f"   - 数据点数: {best['data_points']}个")
    
    print("\n📚 参数选择原则:")
    print("   1️⃣  时间级别选择:")
    print("      • 日线(D): 适合中长期泡沫预测(2-6个月周期)，噪音少，稳定性高")
    print("      • 4小时(4H): 适合短中期预测(1-3个月)，平衡灵敏度和稳定性")
    print("      • 小时(H): 适合短期预测(几周内)，灵敏但易受噪音影响")
    
    print("\n   2️⃣  时间区间选择:")
    print("      • 180-365天: 推荐用于日线级别，捕捉完整泡沫周期")
    print("      • 90-180天: 推荐用于4小时线，关注近期价格动态")
    print("      • 60-120天: 推荐用于小时线，短期趋势分析")
    print("      • 原则: 确保覆盖一个完整的价格上升阶段")
    
    print("\n   3️⃣  模型质量判断:")
    print("      • R² > 0.8: 优秀拟合，预测可信度高")
    print("      • R² > 0.6: 良好拟合，可以参考")
    print("      • R² < 0.6: 拟合较差，谨慎使用")
    print("      • m < 0.35: 强泡沫信号")
    print("      • w在6-13范围: 符合历史泡沫特征")
    
    print("\n   4️⃣  实战建议:")
    print("      • 使用多个时间级别交叉验证")
    print("      • 当多个配置都预测相近的崩盘时间，可信度更高")
    print("      • 关注价格突然偏离LPPL曲线的时刻")
    print("      • LPPL预测崩盘时间窗口，不是精确日期")
    
    print("\n" + "="*90)
    
    return results_sorted


# 使用示例
if __name__ == "__main__":
    print("="*80)
    print("🚀 LPPL模型 - BTC价格高点预测系统")
    print("="*80)
    
    # ================== 模式选择 ==================
    # 取消注释你想要的模式（两个模式二选一）
    
    # 【模式1】参数测试模式 - 自动测试多种时间级别和区间组合
    # 推荐首次使用时运行，找到最佳配置
    # compare_timeframes('data/BTCUSDT_1h.csv', iterations=1000)
    
    # 【模式2】单次预测模式 - 使用特定配置进行详细分析
    # 根据模式1的结果选择最佳配置后使用
    detector = LPPLBubbleDetector()
    detector.load_real_data('data/BTCUSDT_1h.csv', days=365, resample='D')
    detector.fit(iterations=1000)
    detector.report()
    detector.plot(forecast_days=90)
    
    # 输出关键预测信息
    print("\n" + "="*80)
    print("📍 价格崩溃点预测摘要")
    print("="*80)
    pred_info = detector.predict()
    if pred_info:
        print(f"\n🎯 预测崩盘日期: {pred_info['crash_date'].strftime('%Y年%m月%d日 %H:%M')}")
        print(f"💰 预测峰值价格: ${pred_info['peak_price']:,.2f}")
        print(f"⏰ 距今还有: {pred_info['days_to_crash']} 天")
        print(f"🔥 泡沫强度: {pred_info['bubble_intensity']}")
        print(f"📊 模型质量 (R²): {pred_info['r2']:.4f}")
        print(f"📐 关键参数: m={pred_info['m']:.3f}, w={pred_info['w']:.2f}")
        print("\n" + "="*80)
