"""us_macro.py が集めたデータから、配信ボックスの ALL News 用のレポート（JSON）を作る。

出力: data/reports_us/cftc-YYYYMMDD.json  （直近2週ぶん。YYYYMMDD は集計日の火曜）
      data/reports_us/ust-YYYYMMDD.json   （直近21日以内の入札。YYYYMMDD は入札日）
文章は数字からそのまま組み立てる（見通しや売買の判断は書かない）。
"""
import json, pathlib, datetime

ROOT = pathlib.Path(__file__).resolve().parent.parent / "data"
OUT = ROOT / "reports_us"
D = datetime.date.fromisoformat
md = lambda s: f"{int(s[5:7])}/{int(s[8:10])}"
sg = lambda v: ("+" if v > 0 else "−" if v < 0 else "±") + f"{abs(v):,}"
side = lambda v: "買い越し" if v > 0 else "売り越し" if v < 0 else "差し引きゼロ"
dump = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))


def cftc_docs():
    j = json.loads((ROOT / "cftc_cot.json").read_text(encoding="utf-8"))
    mk = j["markets"]
    nk, jy = mk["240743"]["weeks"], mk["097741"]["weeks"]
    if len(nk) < 9 or len(jy) < 9:
        return []
    docs = []
    for back in (1, 2):
        a, b = nk[:len(nk) - back + 1], jy[:len(jy) - back + 1]
        day = a[-1]["date"]
        if b[-1]["date"] != day:
            continue
        net = lambda w: w["nc_long"] - w["nc_short"]

        def block(ws, unit):
            n0, n1 = net(ws[-1]), net(ws[-2])
            streak = 1
            while streak < len(ws) and (net(ws[-1 - streak]) > 0) == (n0 > 0) and net(ws[-1 - streak]) != 0:
                streak += 1
            rows = [[md(w["date"]), f'{w["nc_long"]:,}', f'{w["nc_short"]:,}', sg(net(w)),
                     sg(net(w) - net(ws[i - 1])) if i else "—", f'{w["oi"]:,}']
                    for i, w in list(enumerate(ws))[-8:]][::-1]
            return n0, n1, streak, rows

        n_nk, p_nk, s_nk, r_nk = block(a, "枚")
        n_jy, p_jy, s_jy, r_jy = block(b, "枚")
        wd = "月火水木金土日"[D(day).weekday()]
        pub = D(day) + datetime.timedelta(days=(5 - D(day).weekday()) % 7 or 7)   # 集計日のあとの土曜（日本時間の公表日）
        docs.append((f"cftc-{day.replace('-', '')}", {
            "category": "macro", "kind": "weekly", "slot": "",
            "title": "CFTC建玉明細（シカゴ日経先物・円先物／週次）",
            "date": f"{pub.isoformat()}T05:30:00+09:00",
            "summary": f"{md(day)}（{wd}）時点で、シカゴの円建て日経平均先物の大口投機筋は{abs(n_nk):,}枚の{side(n_nk)}"
                       f"（前週比{sg(n_nk - p_nk)}枚）。円先物は{abs(n_jy):,}枚の{side(n_jy)}（前週比{sg(n_jy - p_jy)}枚）でした。",
            "levels": [{"k": "集計日", "v": f"{md(day)}（{wd}）"},
                       {"k": "日経先物 投機筋ネット", "v": f"{sg(n_nk)}枚"}, {"k": "前週比", "v": f"{sg(n_nk - p_nk)}枚"},
                       {"k": "円先物 投機筋ネット", "v": f"{sg(n_jy)}枚"}, {"k": "前週比", "v": f"{sg(n_jy - p_jy)}枚"}],
            "sections": [
                {"h": "① 今週の数字", "li": [
                    f"日経平均先物（円建て）：大口投機筋は買い{a[-1]['nc_long']:,}枚・売り{a[-1]['nc_short']:,}枚で、差し引き{sg(n_nk)}枚。{side(n_nk)}は{s_nk}週連続。",
                    f"円先物：大口投機筋は買い{b[-1]['nc_long']:,}枚・売り{b[-1]['nc_short']:,}枚で、差し引き{sg(n_jy)}枚。{side(n_jy)}は{s_jy}週連続。",
                    f"建玉の総数は、日経先物が{a[-1]['oi']:,}枚（前週比{sg(a[-1]['oi'] - a[-2]['oi'])}枚）、円先物が{b[-1]['oi']:,}枚（前週比{sg(b[-1]['oi'] - b[-2]['oi'])}枚）。"]},
                {"h": "② 数字の見方", "li": [
                    "「大口投機筋」は、CFTCの区分で Non-Commercial（実需以外の大口）です。ヘッジファンドなどが多く含まれます。",
                    "ネットは「買い建て−売り建て」。プラスは買いに傾き、マイナスは売りに傾いている状態です。",
                    "円先物の買い越しは、円高方向に賭ける持ち高が多いことを示します。",
                    "原則として毎週火曜時点（祝日のある週はずれます）の数字が、米国時間の金曜午後（日本時間の土曜朝）に公表されます。シカゴの円建て日経先物は、大阪の先物に比べて建玉が小さい市場です。"]}],
            "tables": [
                {"title": "日経平均先物（シカゴ・円建て）大口投機筋の持ち高 直近8週",
                 "head": ["集計日", "買い建て", "売り建て", "ネット", "前週比", "建玉の総数"], "rows": r_nk,
                 "note": "単位：枚（1枚＝日経平均×500円）。先物のみ。"},
                {"title": "円先物（シカゴ）大口投機筋の持ち高 直近8週",
                 "head": ["集計日", "買い建て", "売り建て", "ネット", "前週比", "建玉の総数"], "rows": r_jy,
                 "note": "単位：枚（1枚＝1,250万円）。先物のみ。"}],
            "links": [{"label": "CFTC：Commitments of Traders", "url": "https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm"}],
            "source": "CFTC（米商品先物取引委員会）Commitments of Traders の Legacy 形式・先物のみ から作成",
        }))
    return docs


def ust_docs():
    j = json.loads((ROOT / "ust_auctions.json").read_text(encoding="utf-8"))
    JP = {"2-Year": "2年", "10-Year": "10年", "30-Year": "30年"}
    latest = max((r[-1]["auction"] for r in j["terms"].values() if r), default=None)
    if not latest:
        return []
    by = {}
    for t, rows in j["terms"].items():
        for i, x in enumerate(rows):
            if x["auction"] and (D(latest) - D(x["auction"])).days <= 21 and i >= 3:
                by.setdefault(x["auction"], []).append((t, i))
    docs = []
    for day, items in sorted(by.items()):
        items.sort(key=lambda p: list(JP).index(p[0]))
        names = "・".join(JP[t] for t, _ in items)
        lv, li, tables, sm = [{"k": "入札日", "v": f"{md(day)}（米国時間）"}], [], [], []
        for t, i in items:
            rows = j["terms"][t]
            x, prev = rows[i], rows[max(0, i - 6):i]
            avg_btc = sum(p["bid_to_cover"] for p in prev) / len(prev)
            ro = "（リオープン）" if x.get("reopening") == "Yes" else ""
            oku = x["offering"] / 1e8
            lv += [{"k": f"{JP[t]}債 落札利回り", "v": f'{x["high_yield"]:.3f}%'},
                   {"k": f"{JP[t]}債 応札倍率", "v": f'{x["bid_to_cover"]:.2f}倍'}]
            sm.append(f'{JP[t]}債{ro}は落札利回り{x["high_yield"]:.3f}%、応札倍率{x["bid_to_cover"]:.2f}倍'
                      f'（直前{len(prev)}回の平均は{avg_btc:.2f}倍）')
            li.append(f'{JP[t]}債{ro}：発行額{oku:,.0f}億ドル。落札利回り{x["high_yield"]:.3f}%'
                      f'（前回{rows[i - 1]["high_yield"]:.3f}%）。応札倍率{x["bid_to_cover"]:.2f}倍（前回{rows[i - 1]["bid_to_cover"]:.2f}倍、'
                      f'直前{len(prev)}回の平均{avg_btc:.2f}倍）。'
                      + (f'落札の内訳は、間接{x["indirect_pct"]:.1f}%・直接{x["direct_pct"]:.1f}%・プライマリーディーラー{x["dealer_pct"]:.1f}%。'
                         if x.get("indirect_pct") is not None else ""))
            tables.append({"title": f"{JP[t]}債の入札 直近{len(rows[max(0, i - 7):i + 1])}回",
                           "head": ["入札日", "落札利回り", "応札倍率", "発行額", "間接", "直接", "ディーラー"],
                           "rows": [[md(r["auction"]) + ("*" if r.get("reopening") == "Yes" else ""), f'{r["high_yield"]:.3f}%',
                                     f'{r["bid_to_cover"]:.2f}', f'{r["offering"] / 1e8:,.0f}',
                                     *(f'{r[k]:.1f}%' if r.get(k) is not None else "—" for k in ("indirect_pct", "direct_pct", "dealer_pct"))]
                                    for r in rows[max(0, i - 7):i + 1]][::-1],
                           "note": "発行額は億ドル。* はリオープン（既発債の追加発行）。間接・直接・ディーラーは、競争入札の落札額に占める割合。"})
        pub = D(day) + datetime.timedelta(days=1)
        docs.append((f"ust-{day.replace('-', '')}", {
            "category": "macro", "kind": "weekly", "slot": "",
            "title": f"米国債の入札結果（{names}）",
            "date": f"{pub.isoformat()}T03:30:00+09:00",
            "summary": f"{md(day)}（米国時間）の入札で、" + "。".join(sm) + "でした。",
            "levels": lv,
            "sections": [{"h": "① 入札の結果", "li": li},
                         {"h": "② 数字の見方", "li": [
                             "応札倍率は「応札額÷発行額」。高いほど、買いたい注文が多く集まった入札です。",
                             "間接入札者には、海外の中央銀行や機関投資家が多く含まれます。プライマリーディーラーの割合が高い入札は、ほかの買い手が少なかったことを示します。",
                             "落札利回りが入札直前の市場の利回りより高かったか低かったか（テール）は、この資料には含まれていません。"]}],
            "tables": tables,
            "links": [{"label": "TreasuryDirect：Auction Results", "url": "https://www.treasurydirect.gov/auctions/announcements-data-results/"}],
            "source": "米財務省 TreasuryDirect の入札結果データから作成",
        }))
    return docs


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    made = []
    for fn in (cftc_docs, ust_docs):
        try:
            for rid, doc in fn():
                (OUT / f"{rid}.json").write_text(dump(doc), encoding="utf-8")
                made.append(rid)
        except Exception as e:
            print("ERROR", fn.__name__, repr(e))
    keep = set(made)
    for f in OUT.glob("*.json"):   # 古いものは消す（保存済みのものはデータベースに残る）
        if f.stem not in keep:
            f.unlink()
    print("reports:", made)
