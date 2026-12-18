#!/usr/bin/env python3
"""校准卫兵: 最近 W 期 walk-forward 回测
用法: python3 backtest.py [--window 100]
输出 Top-1/2/3 位命中率、mean p(实际)、logloss, 与均匀基线对照并给 σ 判决。
这是防止"在噪声里选算法"的核心机制: 单窗口覆盖率不作数, 校准指标优先。
"""
import json, math, pathlib, argparse

BASE = pathlib.Path(__file__).resolve().parent.parent / "data"
GAMMA, ALPHA, MARKOV_W = 0.995, 1.0, 0.35
HIST_WINDOW = 30  # 2026-12-18 变更: 近30期窗口; --hist-window 9999 = 旧全历史口径对照


def k_probs(H, pos):
    H = H[-HIST_WINDOW:]
    n = len(H)
    cnt = [0.0] * 10
    for dg in H:
        cnt[dg[pos]] += 1
    dirich = [(c + ALPHA) / (n + 10 * ALPHA) for c in cnt]

    w = [0.0] * 10
    tot = 0.0
    for age in range(n):
        wgt = GAMMA ** age
        w[H[n - 1 - age][pos]] += wgt
        tot += wgt
    eb = [(x + 1.0) / (tot + 10.0) for x in w]

    prev = H[-1][pos]
    trans = [0] * 10
    t = 0
    for a, b in zip(H, H[1:]):
        if a[pos] == prev:
            trans[b[pos]] += 1
            t += 1
    mk = [(c + 1.0) / (t + 10.0) for c in trans] if t >= 5 else [0.1] * 10
    mixed = [MARKOV_W * m + (1 - MARKOV_W) * d for m, d in zip(mk, dirich)]
    return [(dirich[i] + eb[i] + mixed[i]) / 3 for i in range(10)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--window", type=int, default=100)
    ap.add_argument("--hist-window", type=int, default=None,
                    help="统计用历史窗口(默认取 HIST_WINDOW=30); 9999=全历史旧口径对照")
    args = ap.parse_args()
    global HIST_WINDOW
    if args.hist_window is not None:
        HIST_WINDOW = args.hist_window

    doc = json.loads((BASE / "draws.json").read_text())
    H = [d["digits"] for d in doc["draws"]]
    nums = [d["num"] for d in doc["draws"]]
    n_all = len(H)
    start = n_all - args.window
    n_pos = args.window * 5

    hit = {1: 0, 2: 0, 3: 0}
    p_samples = []
    ll = 0.0
    for i in range(start, n_all):
        actual = H[i]
        for pos in range(5):
            prob = k_probs(H[:i], pos)
            order = sorted(range(10), key=lambda d: (-prob[d], d))
            a = actual[pos]
            for k in (1, 2, 3):
                hit[k] += a in order[:k]
            p_samples.append(prob[a])
            ll += -math.log(max(prob[a], 1e-12))

    print(f"== 校准卫兵: 最近 {args.window} 期 walk-forward ({nums[start]} ~ {nums[-1]}, n_pos={n_pos}) ==")
    verdict_signal = False
    for k in (1, 2, 3):
        base = 0.1 * k
        rate = hit[k] / n_pos
        se = math.sqrt(base * (1 - base) / n_pos)
        z = (rate - base) / se
        flag = "  ★超2σ!" if abs(z) > 2 else ""
        verdict_signal = verdict_signal or abs(z) > 2
        print(f"  Top-{k} 位命中率: {rate:.1%} (基线 {base:.0%}, z={z:+.2f}σ){flag}")

    mean_p = sum(p_samples) / n_pos
    sd = math.sqrt(sum((x - mean_p) ** 2 for x in p_samples) / (n_pos - 1))
    z_p = (mean_p - 0.10) / max(sd / math.sqrt(n_pos), 1e-9)
    print(f"  mean p(实际): {mean_p:.4f} (均匀 0.10, z={z_p:+.2f}σ)  logloss: {ll/n_pos:.4f} (均匀 2.3026)")
    if z_p > 3:
        print("  ★★★ 疑似信号: mean p 显著高于均匀! 按 CHANGELOG 规则启动算法评审 ★★★")
    elif verdict_signal:
        print("  判决: 命中率超2σ但校准正常 → 大概率窗口噪声, 多窗口复核后再议")
    else:
        print("  判决: 无信号, 概率已校准, 维持 K_prob_ensemble")


if __name__ == "__main__":
    main()
