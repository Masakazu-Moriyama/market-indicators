"""JPX「裁定取引に係る現物株式の売買及び現物ポジション」（日次のExcel）を集め、ALL News 用のレポートを作る。

出典: 日本取引所グループ（東京証券取引所）プログラム売買・裁定取引のページ（前々営業日分を毎営業日16時ごろ掲載、直近10日分）
出力: data/jpx_arb.json                  日付ごとの値（ためていく）
      data/reports_jp/arb-YYYYWww.json   ALL News 用（週ごとに1件。週の途中は上書きして育てる）
"""
import re, json, pathlib, datetime, sys
import requests, xlrd

ROOT = pathlib.Path(__file__).resolve().parent.parent / "data"
PAGE = "https://www.jpx.co.jp/markets/statistics-equities/program/index.html"
H = {"User-Agent": "Mozilla/5.0"}
Z = str.maketrans("０１２３４５６７８９", "0123456789")
md = lambda s: f"{int(s[5:7])}/{int(s[8:10])}"
sg = lambda v: ("+" if v > 0 else "−" if v < 0 else "±") + f"{abs(v):,}"
oku = lambda v: f"{v / 100000:.2f}億株"          # 千株 → 億株


def parse(content, yymmdd):
    sh = xlrd.open_workbook(file_contents=content).sheet_by_index(0)
    g = lambda r, c: sh.cell_value(r, c) if r < sh.nrows and c < sh.ncols else ""
    rows = {}
    for r in range(sh.nrows):
        txt = "".join(str(g(r, c)) for c in range(min(sh.ncols, 4)))
        rows[r] = txt
    pub = None
    for r in range(6):
        for c in range(sh.ncols):
            m = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日", str(g(r, c)).translate(Z))
            if m:
                pub = "%s-%02d-%02d" % (m[1], int(m[2]), int(m[3]))
    r1 = next(r for r, t in rows.items() if "１．裁定取引に係る現物株式の売買" in t)
    r2 = next(r for r, t in rows.items() if "２．裁定取引に係る現物ポジション" in t)
    vol = next(r for r in range(r1, r1 + 5) if "株" in rows[r] and "数" in rows[r] and r > r1)
    pos = next(r for r in range(r2, r2 + 6) if "株" in rows[r] and "数" in rows[r] and r > r2)
    hdr = pos - 1   # 当限 / 翌限以降 / 合計 の並び
    cols = [c for c in range(sh.ncols) if str(g(hdr, c)).strip() in ("当限", "翌限以降", "合計")]
    if len(cols) != 6:
        raise RuntimeError(f"header cols {cols}")
    n = lambda r, c: int(round(float(g(r, c)))) if g(r, c) not in ("", "-") else 0
    vcols = [c for c in range(sh.ncols) if g(vol, c) not in ("", None) and c > 2]
    date = "20%s-%s-%s" % (yymmdd[:2], yymmdd[2:4], yymmdd[4:])
    d = {"date": date, "pub": pub, "sell_vol": n(vol, vcols[0]), "buy_vol": n(vol, vcols[1]),
         "short_near": n(pos, cols[0]), "short_far": n(pos, cols[1]), "short": n(pos, cols[2]),
         "long_near": n(pos, cols[3]), "long_far": n(pos, cols[4]), "long": n(pos, cols[5]),
         "short_chg": n(pos + 1, cols[2]), "long_chg": n(pos + 1, cols[5])}
    if d["short"] != d["short_near"] + d["short_far"] or d["long"] != d["long_near"] + d["long_far"]:
        raise RuntimeError(f"sum check failed {d}")
    return d


def report(days):
    ds = sorted(days)
    last = days[ds[-1]]
    y, w, _ = datetime.date.fromisoformat(last["date"]).isocalendar()
    week = [d for d in ds if datetime.date.fromisoformat(d).isocalendar()[:2] == (y, w)]
    first = days[week[0]]
    prev = days[ds[ds.index(week[0]) - 1]] if ds.index(week[0]) > 0 else None
    tail = ds[-10:]
    rows = [[md(d), f'{days[d]["long"]:,}', sg(days[d]["long_chg"]), f'{days[d]["short"]:,}', sg(days[d]["short_chg"]),
             f'{days[d]["long"] - days[d]["short"]:,}', f'{days[d]["buy_vol"]:,}', f'{days[d]["sell_vol"]:,}'] for d in tail][::-1]
    li = [f'{md(last["date"])}時点の裁定買い残は{last["long"]:,}千株（{oku(last["long"])}）、前日比{sg(last["long_chg"])}千株。',
          f'裁定売り残は{last["short"]:,}千株（{oku(last["short"])}）、前日比{sg(last["short_chg"])}千株。']
    if prev:
        li.append(f'この週（{md(week[0])}〜{md(week[-1])}）の買い残の増減は{sg(last["long"] - prev["long"])}千株、売り残は{sg(last["short"] - prev["short"])}千株（前の週末 {md(prev["date"])} との比較）。')
    li.append(f'買い残のうち当限は{last["long_near"]:,}千株、翌限以降は{last["long_far"]:,}千株。')
    pub = last.get("pub") or last["date"]
    doc = {"category": "macro", "kind": "weekly", "slot": "",
           "title": "裁定取引の残高（東証・日次）",
           "date": f"{pub}T16:00:00+09:00",
           "summary": f'{md(last["date"])}時点で、裁定買い残は{oku(last["long"])}（前日比{sg(last["long_chg"])}千株）、'
                      f'裁定売り残は{oku(last["short"])}（前日比{sg(last["short_chg"])}千株）でした。',
           "levels": [{"k": "基準日", "v": md(last["date"])}, {"k": "裁定買い残", "v": oku(last["long"])},
                      {"k": "前日比", "v": f'{sg(last["long_chg"])}千株'}, {"k": "裁定売り残", "v": oku(last["short"])},
                      {"k": "前日比", "v": f'{sg(last["short_chg"])}千株'}],
           "sections": [{"h": "① 直近の数字", "li": li},
                        {"h": "② 数字の見方", "li": [
                            "裁定買い残は、「先物売り・現物買い」の裁定取引でできた現物の買い持ち高です。先物が現物より割高なときに積み上がりやすく、解消されるときは現物の売りが出ます。",
                            "裁定売り残はその逆で、「先物買い・現物売り」の持ち高です。",
                            "JPXは毎営業日16時ごろに、2営業日前の分を公表します。この項目は週ごとに1件で、週の途中は新しい日の分を足して更新します。",
                            "日次の資料は株数（千株）だけです。金額は、週次の資料にだけ載っています。"]}],
           "tables": [{"title": f"裁定取引の残高と売買 直近{len(tail)}日",
                       "head": ["日付", "買い残", "前日比", "売り残", "前日比", "買い残−売り残", "裁定買い", "裁定売り"], "rows": rows,
                       "note": "単位：千株。全取引参加者の報告の合計。「裁定買い」「裁定売り」は、その日の裁定取引に係る現物株式の買付け・売付け。"}],
           "links": [{"label": "日本取引所グループ：プログラム売買・裁定取引", "url": PAGE}],
           "source": "日本取引所グループ（東京証券取引所）「裁定取引に係る現物株式の売買及び現物ポジション」（日次）から作成"}
    return f"arb-{y}W{w:02d}", doc


def main():
    store = ROOT / "jpx_arb.json"
    days = {}
    if store.exists():
        days = json.loads(store.read_text(encoding="utf-8")).get("days", {})
    page = requests.get(PAGE, headers=H, timeout=60).content.decode("utf-8", "ignore")
    links = re.findall(r'href="([^"]+?/(\d{6})\.xls)"', page)
    err = []
    for href, d in links:
        date = "20%s-%s-%s" % (d[:2], d[2:4], d[4:])
        if date in days:
            continue
        try:
            url = href if href.startswith("http") else "https://www.jpx.co.jp" + href
            days[date] = parse(requests.get(url, headers=H, timeout=60).content, d)
        except Exception as e:
            err.append(f"{d}: {e!r}"[:200])
    days = dict(sorted(days.items()))
    now = datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ")
    store.write_text(json.dumps({"updated": now, "unit": "千株", "err": err, "days": days}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    out = ROOT / "reports_jp"
    out.mkdir(parents=True, exist_ok=True)
    if days:
        rid, doc = report(days)
        for f in out.glob("arb-*.json"):
            if f.stem != rid:
                f.unlink()
        (out / f"{rid}.json").write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print("report:", rid, doc["summary"])
    print("days:", len(days), "links:", len(links), "err:", err)
    sys.exit(0 if days and not (links and len(err) == len(links)) else 1)


if __name__ == "__main__":
    main()
