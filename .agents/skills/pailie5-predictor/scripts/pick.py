#!/usr/bin/env python3
"""排列五命中阶梯预测 + 历史预测自动验证
用法: python3 pick.py
单条命令完成: 验证未验预测 -> 更新 performance.json -> 输出下期阶梯 -> 追加预测记录

算法规范见 SKILL.md「算法实现规范」; 本脚本为唯一权威实现。
"""
import json, pathlib, datetime

BASE = pathlib.Path(__file__).resolve().parent.parent / "data"
GAMMA, ALPHA, MARKOV_W = 0.995, 1.0, 0.35  # 与 2026-10-10 样本外验证版本一致
HIST_WINDOW = 30  # 2026-12-18 用户指令: 统计仅用最近30期(旧全历史版见 CHANGELOG 2026-12-18)


def load(name):
    return json.loads((BASE / name).read_text())


def save(name, obj):
    (BASE / name).write_text(json.dumps(obj, ensure_ascii=False, indent=1))


# ---- K_prob_ensemble (规范见 SKILL.md, 禁止改动参数前不写 CHANGELOG) ----
def k_probs(H, pos):
    H = H[-HIST_WINDOW:]  # 近30期窗口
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


def rank(prob):
    """分数降序, 同分取数字较小者(可复现)"""
    return sorted(range(10), key=lambda d: (-prob[d], d))


def hits_of(pred_k, actual):
    return {"mainHits": sum(1 for p in range(5) if pred_k["predictedDigits"][p] == actual[p]),
            "top2Hits": sum(1 for p in range(5) if actual[p] in pred_k["top2"][p]),
            "top3Hits": sum(1 for p in range(5) if actual[p] in pred_k["top3"][p]),
            "exactHit": pred_k["predictedDigits"] == actual}


def main():
    doc = load("draws.json")
    H = [d["digits"] for d in doc["draws"]]
    by_num = {d["num"]: d["digits"] for d in doc["draws"]}
    today = datetime.date.today().isoformat()

    pred_doc = load("predictions.json") if (BASE / "predictions.json").exists() else {"updatedAt": today, "records": []}
    perf = load("performance.json") if (BASE / "performance.json").exists() else {
        "updatedAt": today, "algorithm": "K_prob_ensemble",
        "levels": {k: {"positionsTotal": 0, "positionsHit": 0, "expectedRate": 0.1 * int(k)}
                   for k in ("1", "2", "3")},
        "tickets": {"total": 0, "fullHit": 0, "zeroHitTop1": 0}}

    # ---- 1. 验证未验预测 ----
    print("== 上期验证 ==")
    for rec in pred_doc["records"]:
        if rec.get("verified") or rec["targetDrawNum"] not in by_num:
            continue
        actual = by_num[rec["targetDrawNum"]]
        try:
            r = hits_of(rec, actual)
        except (IndexError, KeyError, TypeError) as e:
            print(f"  {rec['targetDrawNum']} 期: 记录结构异常跳过自动验证 ({e}), 请人工修复后重跑")
            continue
        rec.update(r, actualDigits=actual, verified=True)
        for k in ("1", "2", "3"):
            key = "mainHits" if k == "1" else f"top{k}Hits"
            perf["levels"][k]["positionsTotal"] += 5
            perf["levels"][k]["positionsHit"] += r[key]
        perf["tickets"]["total"] += 1
        perf["tickets"]["fullHit"] += int(r["exactHit"])
        perf["tickets"]["zeroHitTop1"] += int(r["mainHits"] == 0)
        print(f"  {rec['targetDrawNum']} 期: 主推 {r['mainHits']}/5 | Top-2 {r['top2Hits']}/5 | "
              f"Top-3 {r['top3Hits']}/5  (期望 0.5/1.0/1.5){'  ★全中!' if r['exactHit'] else ''}")

    # ---- 2. 下期阶梯预测 (同期待预测已存在则不重复生成) ----
    target = str(int(doc["latest"]) + 1)
    pending = [r for r in pred_doc["records"]
               if r["targetDrawNum"] == target and not r.get("verified")]
    if pending:
        r = pending[-1]
        print(f"\n== {target} 期命中阶梯预测 (已有待验记录 id={r['id']}, 不重复生成) ==")
        print("主推 (10%/位, 全中0.001%):  " + " ".join(str(d) for d in r["predictedDigits"]))
        print("Top-2  (20%/位, 全中0.032%): " + " ".join("/".join(str(d) for d in t) for t in r["top2"]))
        print("Top-3  (30%/位, 全中0.243%): " + " ".join("/".join(str(d) for d in t) for t in r["top3"]))
        return

    probs = [k_probs(H, p) for p in range(5)]
    ladders = [[rank(probs[p])[:int(k)] for p in range(5)] for k in ("1", "2", "3")]

    print(f"\n== {target} 期命中阶梯预测 ==")
    print(f"主推 (10%/位, 全中0.001%):  " + " ".join(str(ladders[0][p][0]) for p in range(5)))
    print(f"Top-2  (20%/位, 全中0.032%): " + " ".join("/".join(map(str, ladders[1][p])) for p in range(5)))
    print(f"Top-3  (30%/位, 全中0.243%): " + " ".join("/".join(map(str, ladders[2][p])) for p in range(5)))

    rec = {
        "id": max((r["id"] for r in pred_doc["records"]), default=0) + 1,
        "predictedAt": today, "targetDrawNum": target,
        "algorithm": "K_prob_ensemble",
        "predictedDigits": [ladders[0][p][0] for p in range(5)],
        "top2": ladders[1], "top3": ladders[2],
        "positionProbabilities": [[[d, round(probs[p][d], 6)] for d in rank(probs[p])[:4]] for p in range(5)],
        "verified": False, "actualDigits": None,
    }
    pred_doc["records"].append(rec)
    pred_doc["updatedAt"] = today
    perf["updatedAt"] = today
    save("predictions.json", pred_doc)
    save("performance.json", perf)
    print(f"\n已保存预测记录 id={rec['id']} -> {target} 期, 待下期开奖验证")


if __name__ == "__main__":
    main()
