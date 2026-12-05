#!/usr/bin/env python3
"""候補の判定(japanmarket_7)

「まとめて送る」ボタンで作られた GitHub の Issue(題名が「候補」で始まる)を読み、
1品ずつ 出す/要確認/見送り を判定して、結果を Issue にコメントする。

判定の中身(教科書 第3章・第5章・第11章):
  1. NG辞書(キャラクター・ブランド・規制品・大きい物) … 当たれば見送り。要確認の言葉は人が見る
  2. 送料 … 梱包後の重さ(書いていなければ店の設定の既定値)+付属品の重さ → FedEx の送料表
  3. 値付け … ①最安−$1 → フロアを割るなら ②2番目の競合の+10%以内ならフロアの値段 → それ以外は見送り
  4. フロア … 見込み利益 ≥ max(1,500円, 売値×5%)
  5. 仕入値が相場の6割を超える品・資金の上限を超える品は見送り

eBay の値段(最安・2番目・Sold)は人が見て Issue に書く(AI と プログラムは eBay の画面を開かない)。
数字は 店の設定.json から読む。コードに直接書かない。

使い方:
  python automation/judge_issue.py --body-file issue.md --number 12 --out comment.md
  (GitHub Actions からは環境変数 ISSUE_BODY / ISSUE_NUMBER でも渡せる)
"""
import argparse
import csv
import datetime as dt
import json
import math
import os
import re
import sys
import unicodedata
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
JST = ZoneInfo("Asia/Tokyo")


def load_json(rel):
    with open(ROOT / rel, encoding="utf-8") as f:
        return json.load(f)


def norm(s):
    return unicodedata.normalize("NFKC", s or "").lower()


def num(s):
    """'¥3,500' '3500円' '$89.99' → 数。読めなければ None"""
    if s is None:
        return None
    s = unicodedata.normalize("NFKC", str(s)).replace(",", "")
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    return float(m.group()) if m else None


# ---------- Issue の本文を読む ----------

FIELD_ALIASES = {
    "url": "URL", "URL": "URL", "仕入元URL": "URL",
    "商品名": "商品名", "タイトル": "商品名",
    "仕入値": "仕入値", "仕入値(円)": "仕入値", "価格": "仕入値",
    "説明": "説明",
    "eBay最安$": "最安", "最安$": "最安", "eBay最安": "最安",
    "2番目$": "2番目", "eBay2番目$": "2番目",
    "Sold$": "Sold", "eBay Sold$": "Sold",
    "重さkg": "重さ", "重さ": "重さ",
    "メモ": "メモ",
}


def parse_body(body):
    """### で区切った1品ずつのブロックを、キー: 値 で読む"""
    items = []
    for block in re.split(r"^###\s*", body or "", flags=re.M)[1:]:
        it = {}
        for line in block.splitlines():
            m = re.match(r"\s*([^:：]+?)\s*[:：]\s*(.*)$", line)
            if not m:
                continue
            key = FIELD_ALIASES.get(m.group(1).strip())
            if key and key not in it:
                it[key] = m.group(2).strip()
        if it.get("URL") or it.get("商品名"):
            items.append(it)
    return items


# ---------- 1. NG辞書 ----------

def ng_check(text, ng):
    t = norm(text)
    for w in ng.get("打ち消しの例外", []):
        t = t.replace(norm(w), " ")
    hard = []
    for k, words in ng.items():
        if k.startswith("_") or k in ("要確認", "打ち消しの例外"):
            continue
        for w in words:
            if norm(w) and norm(w) in t:
                hard.append(f"{k}:{w}")
    soft = [w for w in ng.get("要確認", []) if norm(w) in t]
    return hard, soft


# ---------- 2. 送料 ----------

NEG = r"(なし|無し|ありません|欠品|付属しません|無)"


def acc_weight(text, cfg):
    """付属品の重さ(kg)。「なし・欠品」の打ち消しは数えない(本店の23章と同じ考え方)"""
    t = norm(text)
    w = cfg["付属品の重さ_kg"]
    add, found = 0.0, []

    def has(pat):
        for m in re.finditer(pat, t):
            tail = t[m.end():m.end() + 6]
            if not re.match(r"\s*[:：]?\s*" + NEG, tail):
                return True
        return False

    if has(r"(元箱|外箱|化粧箱|箱付|箱あり|箱有|付属品完備)"):
        add += w["元箱"]; found.append("元箱")
    if has(r"(ケース付|ケースあり|ケース有|バッグ付|ポーチ付|ソフトケース|ハードケース)"):
        add += w["バッグ・ケース"]; found.append("ケース")
    small = len(re.findall(r"(充電器|ケーブル|アダプター|ストラップ|リモコン|説明書|取扱説明書|保証書)", t))
    if small:
        add += w["小物1つ"] * small; found.append(f"小物{small}つ")
    return add, found


def shipping_yen(kg, cfg):
    table = {float(k): v for k, v in cfg["送料_FedEx_ICP_米国向け_円"].items() if not k.startswith("_")}
    for band in sorted(table):
        if kg <= band + 1e-9:
            return band, table[band]
    return None, None


# ---------- 3〜4. 値付けとフロア ----------

def profit(price, cost, ship, f):
    rate = f["見積用レート_円"]
    k = 1 - f["eBay手数料_率"] - f["広告費_率"] - f["米国関税_率"]
    return price * rate * k - cost - ship


def floor_ok(price, cost, ship, f):
    p = profit(price, cost, ship, f)
    need = max(f["フロア_利益_円"], price * f["見積用レート_円"] * f["フロア_利益率"])
    return p >= need, p


def min_price(cost, ship, f):
    """フロアを守れる最低の売値(ドル・$x.99 に切り上げ)"""
    rate = f["見積用レート_円"]
    k = 1 - f["eBay手数料_率"] - f["広告費_率"] - f["米国関税_率"]
    p = max((cost + ship + f["フロア_利益_円"]) / (rate * k),
            (cost + ship) / (rate * (k - f["フロア_利益率"])))
    return round(math.ceil(p + 0.01) - 0.01, 2)


def judge_one(it, cfg, ng):
    f = cfg["値付けの式_第5章"]
    res = {"URL": it.get("URL", ""), "商品名": it.get("商品名", "")}
    reasons = []

    hard, soft = ng_check(f"{it.get('商品名', '')} {it.get('説明', '')}", ng)
    if hard:
        return {**res, "判定": "見送り", "理由": "NG辞書 " + "・".join(hard[:3])}

    cost = num(it.get("仕入値"))
    if not cost:
        return {**res, "判定": "要確認", "理由": "仕入値が読めない(Issue の 仕入値 を書いてください)"}
    cap = cfg["資金の上限"]["1品の仕入値の上限_円"]
    if cost > cap:
        return {**res, "判定": "見送り", "理由": f"仕入値 {cost:,.0f}円 が資金の上限 {cap:,}円 を超える"}

    kg = num(it.get("重さ")) or cfg["重さが書いていないとき_kg"]
    add, found = acc_weight(f"{it.get('商品名', '')} {it.get('説明', '')}", cfg)
    kg_total = kg + add
    if kg_total > cfg["重さの上限_kg"]:
        return {**res, "判定": "見送り", "理由": f"重さ {kg_total:.1f}kg が上限を超える"}
    band, ship = shipping_yen(kg_total, cfg)
    res.update({"重さ": f"{kg_total:.1f}kg" + (f"(付属品 {'・'.join(found)} 込み)" if found else ""), "送料": ship})

    low, second, sold = num(it.get("最安")), num(it.get("2番目")), num(it.get("Sold"))
    market = low or sold
    if not market:
        return {**res, "判定": "要確認", "理由": "eBayの値段が空(最安$ か Sold$ を書くと判定します)"}

    if cost > market * f["見積用レート_円"] * f["仕入値の上限_相場に対する割合"]:
        return {**res, "判定": "見送り",
                "理由": f"仕入値が相場 ${market:.2f} の{f['仕入値の上限_相場に対する割合']:.0%}を超える"}

    pmin = min_price(cost, ship, f)
    res["最低売値"] = pmin
    if low:
        cand = round(low - f["最安から下げる_ドル"], 2)
        ok, p = floor_ok(cand, cost, ship, f)
        if ok:
            price, how = cand, "①最安−$1"
        elif second and pmin <= second * (1 + f["2番目の競合の許容幅"]):
            price, how = pmin, "①フロアの値段(2番目の+10%以内)"
        else:
            return {**res, "判定": "見送り",
                    "理由": f"最低売値 ${pmin:.2f} が最安 ${low:.2f} より高い"
                            + (f"・2番目 ${second:.2f} の+10%も超える" if second else "(2番目$ を書けば再判定)")}
    else:
        cand = math.floor(sold) - 0.01 if sold >= 1 else sold
        ok, p = floor_ok(cand, cost, ship, f)
        if not ok:
            return {**res, "判定": "見送り", "理由": f"最低売値 ${pmin:.2f} が Sold ${sold:.2f} より高い"}
        price, how = cand, "②Sold の実勢"

    ok, p = floor_ok(price, cost, ship, f)
    res.update({"売値": price, "値付け": how, "見込み利益": round(p),
                "利益率": p / (price * f["見積用レート_円"])})
    if soft:
        res.update({"判定": "要確認", "理由": "言葉を人が確かめる: " + "・".join(soft[:4])})
    else:
        res.update({"判定": "出す", "理由": ""})
    return res


# ---------- 出力 ----------

def comment_md(results, number):
    now = dt.datetime.now(JST).strftime("%Y-%m-%d %H:%M JST")
    go = sum(r["判定"] == "出す" for r in results)
    lines = [f"## 判定の結果({now})", "",
             f"出す **{go}** / 要確認 **{sum(r['判定'] == '要確認' for r in results)}**"
             f" / 見送り **{sum(r['判定'] == '見送り' for r in results)}**", "",
             "| # | 判定 | 商品名 | 売値 | 見込み利益 | 送料(重さ) | 理由・値付け |",
             "|---|---|---|---|---|---|---|"]
    mark = {"出す": "✅ 出す", "要確認": "🟡 要確認", "見送り": "⛔ 見送り"}
    for i, r in enumerate(results, 1):
        name = (r["商品名"] or r["URL"])[:40].replace("|", "/")
        price = f"${r['売値']:.2f}" if r.get("売値") else "—"
        prof = f"{r['見込み利益']:,}円({r['利益率']:.0%})" if r.get("見込み利益") is not None else "—"
        ship = f"{r['送料']:,}円({r['重さ']})" if r.get("送料") else "—"
        why = r["理由"] or r.get("値付け", "")
        lines.append(f"| {i} | {mark[r['判定']]} | [{name}]({r['URL']}) | {price} | {prof} | {ship} | {why} |")
    lines += ["", "Issue の本文を直して保存すると、もう一度判定します(eBayの値段・重さを足したときなど)。",
              "見込みの数字は 店の設定.json の式(為替150円・手数料15%・広告2.2%・関税15%・FedExの送料)です。"]
    return "\n".join(lines)


def save(results, number):
    stamp = dt.datetime.now(JST).strftime("%Y%m%d_%H%M%S")
    out = ROOT / "data" / "判定" / f"{stamp}_issue{number}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"issue": number, "結果": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    cand = ROOT / "data" / "出す候補.csv"
    new = not cand.exists()
    with open(cand, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["判定日時", "issue", "仕入元URL", "商品名", "売値(ドル)", "見込み利益(円)", "送料(円)", "値付け", "状態"])
        for r in results:
            if r["判定"] == "出す":
                w.writerow([stamp, number, r["URL"], r["商品名"], r["売値"], r["見込み利益"], r["送料"], r["値付け"], "出品待ち"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--body-file")
    ap.add_argument("--number", default=os.environ.get("ISSUE_NUMBER", "0"))
    ap.add_argument("--out", default="comment.md")
    ap.add_argument("--no-save", action="store_true")
    a = ap.parse_args()
    body = Path(a.body_file).read_text(encoding="utf-8") if a.body_file else os.environ.get("ISSUE_BODY", "")
    cfg, ng = load_json("店の設定.json"), load_json("data/NG辞書.json")
    items = parse_body(body)
    if not items:
        Path(a.out).write_text("品が読めませんでした。「### 1」「URL: …」の形になっているか確かめてください。", encoding="utf-8")
        return 0
    results = [judge_one(it, cfg, ng) for it in items]
    Path(a.out).write_text(comment_md(results, a.number), encoding="utf-8")
    if not a.no_save:
        save(results, a.number)
    print(json.dumps({"件数": len(results), "出す": sum(r["判定"] == "出す" for r in results)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
