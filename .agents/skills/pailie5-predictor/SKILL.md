---
name: pailie5-predictor
description: >
  体彩排列五命中导向预测：概率校准选号 + 命中覆盖阶梯 + 全自动验证闭环。
  当用户提到排列五预测、排列5预测、预测中、下期号码、命中、选号、推荐号码等关键词时触发。
  数据独立管理（draws.json 追加式），每次执行自动同步最新开奖、验证历史预测、输出下期命中阶梯。
  本 skill 是 pailie5-analyzer 研究结论的工程化落地：脚本为唯一权威实现，保证可复现。
---

# 排列五命中导向预测系统

## 重要声明（研究结论，必须诚实输出）

排列五每期为独立均匀随机事件。截至 2026-10 的全部实验证据：
1055 期七类假设检验（均匀性/马尔可夫/重复率/热号延续/冷号回补/跨位关联/和值自相关）全部通过均匀原假设；
50 期严格样本外验证 K_prob_ensemble：mean p(实际)=0.1009≈0.10，logloss≈均匀基线；
300 期滚动窗口覆盖率回落至 20.6%；ML/泊松/加大期数实验均无超越。

**因此本系统的命中优化边界为两个量：**
1. **排序质量**：各算法经校准后并列，选三窗口主推命中率第一的 K_prob_ensemble 为默认（已验证最优排序）
2. **每位覆盖数字个数**：命中概率是覆盖数的函数（见覆盖阶梯），与算法无关

**本 skill 不宣称超越基线的预测力；校准卫兵每期自动监测，若 mean p(实际) 显著偏离 0.10（>3σ）
将在输出中标记「疑似信号」，届时按 CHANGELOG 规则启动算法评审。**

---

## 命中概率事实（每次输出附带）

- 玩法：5 位，每位 0-9，全部按顺序对上才中奖，概率 **1/100,000 = 0.001%**
- 单注主推：每位 10%；5 位全灭概率 0.9⁵ = 59.05%（期望内常态，每两期约一次）

### 覆盖阶梯（命中概率 = (k/10)⁵）

| 档位 | 每位覆盖 | 每位命中率 | 5位全中概率 | 5位全灭概率 | 至少命中1位 |
|------|---------|-----------|------------|------------|------------|
| Top-1 主推 | 1 个 | 10% | 0.001% | 59.05% | 40.95% |
| Top-2 | 2 个 | 20% | 0.032% | 32.77% | 67.23% |
| Top-3 | 3 个 | 30% | 0.243% | 16.81% | 83.19% |

---

## 算法实现规范（scripts/ 为唯一权威实现，禁止另行口算）

当前主算法 **K_prob_ensemble**，参数与实现细节如下（2026-12-18 起统计窗口为**最近30期**，旧全历史版见 CHANGELOG）：

```text
统计窗口: 仅用最近 30 期开奖数据（所有分量共用）
H_dirichlet_positional: p = (count + 1.0) / (n + 10.0)          # alpha=1.0, n=30
I_recency_eb:           w_d = Σ gamma^age, gamma=0.995          # age=0 为最新一期, 窗口30期内权重0.86~1.0
                        p = (w_d + 1.0) / (Σw + 10.0)
J_markov_mixed:         窗口内转移计数≥5: p_mk = (c+1)/(tot+10)；否则 p_mk = 0.1
                        p = 0.35*p_mk + 0.65*p_dirichlet        # markovWeight=0.35
K_prob_ensemble:        三者等权算术平均
排序规则:               分数降序，同分取数字较小者（保证可复现）
```

数字为 0-based 整数（0-9），无 numpy bincount 偏移问题。

---

## 执行流程

### 步骤 0：Git 同步

```bash
cd <仓库根目录> && git pull origin main --rebase 2>/dev/null || echo "pull skipped"
```

正式推送走本地 `git push origin main`（凭据已配置）或 GitHub MCP。

### 步骤 1：数据同步（脚本化）

```bash
python3 .agents/skills/pailie5-predictor/scripts/fetch_draws.py
```

- 数据源：`https://webapi.sporttery.cn/gateway/lottery/getHistoryPageListV1.qry?gameNo=350133&provinceId=0&pageSize=100&pageNo={page}&isSpecial=0`
- **必须带请求头 `Referer: https://static.sporttery.cn/`，否则返回 WAF 拦截页（2026-10-10 实测踩坑）**
- `termNum` 参数在排列五接口不生效，必须用 `pageNo` 翻页；每页间隔 ≥0.4s
- `draws.json` 追加式：只补新期号，绝不删除旧记录；初始化至少 1000 期
- 期号升序存储，`latest` 为最大期号

### 步骤 2：预测 + 自动验证（脚本化）

```bash
python3 .agents/skills/pailie5-predictor/scripts/pick.py
```

单条命令完成：验证所有 `verified=false` 的历史预测 → 更新 `performance.json` → 生成下期
命中阶梯预测 → 追加 `predictions.json` 记录。

### 步骤 3：校准卫兵

```bash
python3 .agents/skills/pailie5-predictor/scripts/backtest.py --window 100
```

对最近 W 期 walk-forward 回测，输出：

- Top-1/Top-2/Top-3 位命中率 vs 基线 10%/20%/30%（±2σ 区间）
- **mean p(实际)** vs 0.10（校准指标，方差最小、最难被运气欺骗）
- logloss vs 均匀基线 2.3026
- 判决：全部落在噪声区 → 「无信号，维持 K」；mean p > 3σ → 「★疑似信号，启动评审」

### 输出格式

```text
## {期号} 期命中阶梯预测

主推 (10%/位, 全中0.001%):  X X X X X
Top-2  (20%/位, 全中0.032%): X/Y X/Y X/Y X/Y X/Y
Top-3  (30%/位, 全中0.243%): X/Y/Z ...

### 上期验证
主推: N/5 | Top-2: N/5 | Top-3: N/5  (期望: 0.5/1.0/1.5)

### 校准卫兵 (最近100期)
mean p(实际)=0.1002 (均匀0.10, +0.6σ) → 无信号，概率已校准
```

### 步骤 4：提交推送

```bash
cd <仓库根目录>
git add .agents/skills/pailie5-predictor/data/
git commit -m "update: $(date +%Y-%m-%d) 排列五命中阶梯预测"
git push origin main
```

---

## 数据文件结构

| 文件 | 说明 |
|------|------|
| `data/draws.json` | 历史开奖库（追加式，≥1000期，含 updatedAt/latest/totalDraws/draws） |
| `data/predictions.json` | 预测记录（predictedDigits/top2/top3/验证字段/algorithm） |
| `data/performance.json` | 运行统计（各档位命中数/总位数/全中次数，与期望对照） |

---

## 变更规则（必须遵守）

1. 任何算法/参数/流程修改，**先写 CHANGELOG.md 再实施**，含变更前后指标对比与恢复方法
2. 算法比较只认：多窗口 walk-forward + ±2σ + 校准指标（mean p/logloss），单窗口覆盖率不作数
3. 覆盖率单窗口 σ≈2.5%（100期窗口），算法间 <1% 差距一律视为噪声
4. 主推 0/5 全灭为期望内波动（59.05%），不构成换算法理由
5. 被替换算法保留 `*_orig` 变体或 git 历史

---

## 用户指令速查

| 用户说 | 执行 |
|--------|------|
| 预测排列五 / 下期号码 | 流程 0→1→2→4 |
| 排列五准确率 / 校准 | 流程 3，输出校准卫兵 |
| 提高中奖率 | 解释覆盖阶梯：命中概率=(k/10)⁵，覆盖数是唯一杠杆 |
| 连续没中是不是算法坏了 | 0/5 全灭期望 59.05%，展示 performance.json 与期望对照 |
