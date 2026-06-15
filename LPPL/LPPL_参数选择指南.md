# LPPL模型参数选择指南

## 🎯 两大核心问题

### 问题1：时间级别选择（小时 vs 日线）

| 时间级别 | 适用场景 | 优点 | 缺点 | 推荐时间区间 |
|---------|---------|------|------|------------|
| **日线 (D)** | 中长期泡沫预测 | • 噪音少<br>• 稳定性高<br>• 适合2-6个月周期 | • 反应较慢<br>• 短期变化不敏感 | 180-540天 |
| **4小时 (4H)** | 短中期预测 | • 平衡灵敏度和稳定性<br>• 适合1-3个月周期 | • 需要更多计算 | 90-180天 |
| **小时 (H)** | 短期预测 | • 高度灵敏<br>• 捕捉快速变化 | • 噪音大<br>• 容易过拟合 | 60-120天 |

### 问题2：时间区间选择

**核心原则**：必须覆盖一个**完整的价格上升阶段**

#### 推荐配置

```python
# 保守配置 - 适合中长期投资者
detector.load_real_data('data/BTCUSDT_1h.csv', days=365, resample='D')

# 平衡配置 - 适合波段交易者
detector.load_real_data('data/BTCUSDT_1h.csv', days=180, resample='4H')

# 激进配置 - 适合短线交易者
detector.load_real_data('data/BTCUSDT_1h.csv', days=90, resample='H')
```

---

## 🔬 如何使用参数测试工具

### 步骤1：运行参数对比测试

```python
# 自动测试7种不同配置，找到最佳组合
compare_timeframes('data/BTCUSDT_1h.csv', iterations=500)
```

程序会自动测试：
- 半年-日线
- 1年-日线  
- 1.5年-日线
- 3个月-4小时
- 半年-4小时
- 2个月-小时
- 4个月-小时

### 步骤2：查看测试结果

系统会输出：
- ✅ 按R²排序的配置排名
- 🎯 最佳配置推荐
- 💡 专业建议和原则

### 步骤3：使用最佳配置运行详细预测

根据测试结果，选择R²最高的配置：

```python
detector = LPPLBubbleDetector()
detector.load_real_data('data/BTCUSDT_1h.csv', days=365, resample='D')
detector.fit(iterations=1000)
detector.report()
detector.plot(forecast_days=90)
```

---

## 📊 模型质量评估标准

### R² (拟合优度)
- **R² > 0.8**：🟢 优秀拟合，预测可信度高
- **R² > 0.6**：🟡 良好拟合，可以参考  
- **R² < 0.6**：🔴 拟合较差，谨慎使用

### m值 (泡沫指数)
- **m < 0.25**：极强泡沫信号 🔴
- **m < 0.35**：强泡沫信号 🟠
- **m < 0.50**：中等泡沫 🟡
- **m > 0.50**：弱泡沫或无泡沫 🟢

### w值 (振荡频率)
- **6 < w < 13**：符合历史泡沫特征 ✅
- **其他范围**：可能不是典型泡沫 ⚠️

---

## 🎓 实战经验与建议

### 1. 多时间级别交叉验证

```python
# 同时测试3个时间级别
configs = [
    ('data/BTCUSDT_1h.csv', 365, 'D'),    # 长期
    ('data/BTCUSDT_4h.csv', 180, '4H'),   # 中期  
    ('data/BTCUSDT_1h.csv', 90, 'H'),     # 短期
]

for filepath, days, resample in configs:
    detector = LPPLBubbleDetector()
    detector.load_real_data(filepath, days=days, resample=resample)
    detector.fit()
    detector.report()
```

**如果多个时间级别预测相近的崩盘时间 → 可信度更高！**

### 2. 动态调整策略

- **牛市早期**：使用较长时间区间（365天），捕捉整个上升趋势
- **牛市中期**：使用中等时间区间（180天），平衡长短期信号
- **牛市末期**：使用较短时间区间（90天），关注近期加速信号

### 3. 信号确认清单

✅ R² > 0.7  
✅ m < 0.4  
✅ 6 < w < 13  
✅ 多个时间级别预测一致  
✅ 价格处于超指数增长阶段  

**满足4项以上 → 强烈泡沫信号**

### 4. 关键时刻

- ⚠️ **价格突然偏离LPPL曲线** → 可能崩盘提前发生
- ⚠️ **振荡加剧** → 接近临界点  
- ⚠️ **成交量异常** → 需结合其他指标

---

## ⚡ 快速开始

### 方案A：自动找最佳参数（推荐新手）

```python
python my_lppl_model.py  # 默认运行参数测试
```

### 方案B：手动指定参数（推荐老手）

```python
detector = LPPLBubbleDetector()
detector.load_real_data('data/BTCUSDT_1h.csv', days=365, resample='D')
detector.fit(iterations=1000)
detector.report()
detector.plot()
```

---

## 📌 重要提醒

1. **LPPL预测的是时间窗口，不是精确日期**
2. **崩盘可能提前或延后发生**  
3. **需要结合其他指标（成交量、持仓量、资金流向等）**
4. **历史规律不代表未来，仅供参考**
5. **不构成投资建议，风险自负**

---

## 🔗 参考文献

- Sornette, D. (2003). *Why Stock Markets Crash*
- Johansen, A., & Sornette, D. (2001). *Large Stock Market Price Drawdowns*
- Zhang, Q. et al. (2016). *LPPL Bubble Indicators Over Two Centuries*
