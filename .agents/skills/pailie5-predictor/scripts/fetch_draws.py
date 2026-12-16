#!/usr/bin/env python3
"""排列五历史数据同步（追加式）
用法: python3 fetch_draws.py [--target 1000]
- 已有库: 只追加新期号, 不删旧记录
- 空库: 拉取至 target 期(默认1000)
注意: 必须带 Referer 头, 否则被 WAF 拦截; termNum 参数无效, 用 pageNo 翻页
"""
import json, time, argparse, pathlib, datetime, urllib.request

API = ("https://webapi.sporttery.cn/gateway/lottery/getHistoryPageListV1.qry"
       "?gameNo=350133&provinceId=0&pageSize=100&pageNo={page}&isSpecial=0")
HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"),
    "Referer": "https://static.sporttery.cn/",  # 缺失会被 WAF 拦截(2026-10-10 实测)
    "Origin": "https://static.sporttery.cn",
    "Accept": "application/json",
}
DATA = pathlib.Path(__file__).resolve().parent.parent / "data" / "draws.json"


def fetch_page(page):
    req = urllib.request.Request(API.format(page=page), headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as r:
        payload = json.loads(r.read().decode("utf-8"))
    rows = payload.get("value", {}).get("list") or []
    return [{"num": str(row["lotteryDrawNum"]),
             "date": row["lotteryDrawTime"],
             "digits": [int(c) for c in row["lotteryDrawResult"].split()]}
            for row in rows]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", type=int, default=1000, help="初始化目标期数")
    args = ap.parse_args()

    doc = json.loads(DATA.read_text()) if DATA.exists() else None
    known = {d["num"] for d in doc["draws"]} if doc else set()
    newest_known = max(known, key=int) if known else None

    new_rows, page, stale_pages = [], 1, 0
    while True:
        rows = fetch_page(page)
        if not rows:
            break
        fresh = [r for r in rows if r["num"] not in known]
        new_rows.extend(fresh)
        known.update(r["num"] for r in rows)
        page_oldest = min(int(r["num"]) for r in rows)
        if newest_known and page_oldest <= int(newest_known):
            break  # 已覆盖到本地最新一期
        if not newest_known and len(known) >= args.target:
            break  # 初始化已够量
        stale_pages = stale_pages + 1 if not fresh else 0
        if stale_pages >= 2:
            break
        page += 1
        time.sleep(0.45)

    draws = (doc["draws"] if doc else []) + new_rows
    seen = set()
    uniq = []
    for d in sorted(draws, key=lambda x: int(x["num"])):  # 升序, 去重
        if d["num"] not in seen:
            seen.add(d["num"])
            uniq.append(d)

    doc = {
        "updatedAt": datetime.date.today().isoformat(),
        "source": "official sporttery api gameNo=350133",
        "totalDraws": len(uniq),
        "dataRange": f"{uniq[0]['num']} - {uniq[-1]['num']}",
        "dateRange": f"{uniq[0]['date']} ~ {uniq[-1]['date']}",
        "latest": uniq[-1]["num"],
        "draws": uniq,
    }
    DATA.parent.mkdir(parents=True, exist_ok=True)
    DATA.write_text(json.dumps(doc, ensure_ascii=False, indent=1))
    print(f"draws: {len(uniq)} 期 (新增 {len(new_rows)}), "
          f"范围 {doc['dataRange']}, 最新 {doc['latest']} ({uniq[-1]['date']})")


if __name__ == "__main__":
    main()
