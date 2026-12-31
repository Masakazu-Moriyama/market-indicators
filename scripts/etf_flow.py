"""日経225型・TOPIX型ETF（各4銘柄）の設定・交換金額を、純資産総額と基準価額から計算する。

出典: 投資信託協会「投信総合検索ライブラリー」の基準価額・純資産総額CSV
計算: 設定・交換金額 = 当日の純資産総額 − 前日の純資産総額 ×（当日の基準価額 ÷ 前日の基準価額）
      （値動きによる増減を除いた残り。基準価額が円単位のため、大きい銘柄で1日数億円の誤差がある）
出力: data/etf_flow.json                    直近500営業日ぶん
      data/etf_flow/etfflow-YYYYMMDD.json   配信ボックス「集計データ」用（直近5営業日ぶん、各250日）
"""
import csv, io, json, pathlib, re, sys, time, datetime
import requests

LIB = "https://toushin-lib.fwg.ne.jp/FdsWeb/FDST030000/csv-file-download?isinCd={i}&associFundCd={a}"
NK = "https://indexes.nikkei.co.jp/nkave/historical/nikkei_stock_average_daily_jp.csv"
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
     "Referer": "https://toushin-lib.fwg.ne.jp/FdsWeb/FDST999900"}
GROUPS = [
    ("日経225型", "日経平均", [("1321", "JP3027650005", "01311017"), ("1320", "JP3027640006", "04314017"),
                         ("1330", "JP3027660004", "02313017"), ("1346", "JP3047040005", "03312092")]),
    ("TOPIX型", "TOPIX", [("1306", "JP3027630007", "01312017"), ("1305", "JP3027620008", "04315017"),
                        ("1308", "JP3039100007", "0231701C"), ("1348", "JP3047060003", "03311095")]),
]
KEEP, SPAN, DOCS = 500, 250, 5
SRC = "投資信託協会「投信総合検索ライブラリー」の基準価額・純資産総額から計算"
ROOT = pathlib.Path(__file__).resolve().parent.parent / "data"
ERR = []


def fund(isin, assoc):
    """{日付: (基準価額, 純資産総額[百万円])}"""
    last = None
    for _ in range(3):
        try:
            r = requests.get(LIB.format(i=isin, a=assoc), headers=H, timeout=90)
            r.raise_for_status()
            out = {}
            for row in csv.reader(io.StringIO(r.content.decode("shift_jis", errors="ignore"))):
                m = re.match(r"(\d{4})年(\d{2})月(\d{2})日", row[0] if row else "")
                if m and row[1] and row[2]:
                    out["-".join(m.groups())] = (float(row[1]), float(row[2]))
            if len(out) > SPAN:
                return out
            last = f"rows={len(out)}"
        except Exception as e:
            last = repr(e)[:160]
        time.sleep(3)
    raise RuntimeError(last)


def flows(f):
    """{日付: 設定・交換金額[億円]}"""
    ds = sorted(f)
    out = {}
    for p, d in zip(ds, ds[1:]):
        (pv, pa), (nv, na) = f[p], f[d]
        if pv > 0:
            r = nv / pv
            while r > 3:   # 基準価額の単位（10口あたり→100口あたり等）が変わった日は、桁をそろえる
                r /= 10
            while r < 1 / 3:
                r *= 10
            out[d] = round((na - pa * r) / 100, 1)
    return out


def nikkei():
    r = requests.get(NK, headers=H, timeout=60)
    r.raise_for_status()
    out = {}
    for row in csv.reader(io.StringIO(r.content.decode("shift_jis", errors="ignore"))):
        m = re.match(r"(\d{4})/(\d{1,2})/(\d{1,2})$", row[0] if row else "")
        if m:
            out["%s-%02d-%02d" % (m[1], int(m[2]), int(m[3]))] = round(float(row[1].replace(",", "")))
    return out


def topix():
    r = requests.get("https://stooq.com/q/d/l/?s=^tpx&i=d", headers={"User-Agent": H["User-Agent"]}, timeout=60)
    r.raise_for_status()
    out = {row["Date"]: round(float(row["Close"]), 1) for row in csv.DictReader(io.StringIO(r.text))}
    if len(out) < SPAN:
        raise RuntimeError(f"rows={len(out)}")
    return out


def cme_nikkei():
    """日経225先物（CME・円建て、期近つなぎ）の終値。Yahoo Financeのチャート用データ"""
    r = requests.get("https://query1.finance.yahoo.com/v8/finance/chart/NIY%3DF?range=3y&interval=1d",
                     headers={"User-Agent": H["User-Agent"]}, timeout=60)
    r.raise_for_status()
    res = r.json()["chart"]["result"][0]
    out = {}
    for t, c in zip(res["timestamp"], res["indicators"]["quote"][0]["close"]):
        if c:
            out[datetime.datetime.utcfromtimestamp(t).strftime("%Y-%m-%d")] = round(c)
    if len(out) < SPAN:
        raise RuntimeError(f"rows={len(out)}")
    return out


def ma5(series, X):
    """Xの各日について、その日までの直近5営業日の平均（値のない日は直前の値で埋める）"""
    ks, vals, last = sorted(series), [], None
    import bisect
    for d in X:
        i = bisect.bisect_right(ks, d)
        last = series[ks[i - 1]] if i else last
        vals.append(last)
    out = []
    for i in range(len(X)):
        w = [v for v in vals[max(0, i - 4):i + 1] if v is not None]
        out.append(round(sum(w) / len(w)) if len(w) == 5 else None)
    return out


def main():
    data = {}
    for _, _, funds in GROUPS:
        for code, isin, assoc in funds:
            data[code] = fund(isin, assoc)
            print(code, len(data[code]), max(data[code]))
            time.sleep(1)
    X = sorted(data["1321"])[-KEEP:]
    idx = {}
    for name, cands, proxy in (
            ("日経平均", [("日経225先物（CME・円建て）の5日移動平均線", cme_nikkei), ("日経平均の5日移動平均線", nikkei)], "1321"),
            ("TOPIX", [("TOPIXの5日移動平均線", topix)], "1306")):
        for label, fn in cands:
            try:
                v = fn()
                if sum(d in v for d in X[-SPAN:]) < SPAN * 0.85:
                    raise RuntimeError("日付が足りない")
                idx[name] = (label, v)
                break
            except Exception as e:
                ERR.append(f"{label}: {e!r}"[:200])
        if name not in idx:  # 指数や先物が取れないときは、連動するETFの基準価額で代用する
            ds, lv, pv, pr = sorted(data[proxy]), 1.0, None, {}
            for d in ds:  # 単位変更の桁ずれをならして、最新の単位にそろえる
                nv = data[proxy][d][0]
                if pv:
                    r = nv / pv
                    while r > 3:
                        r /= 10
                    while r < 1 / 3:
                        r *= 10
                    lv *= r
                pr[d], pv = lv, nv
            k = data[proxy][ds[-1]][0] / lv
            idx[name] = (f"{proxy}の基準価額（{name}に連動）の5日移動平均線", {d: round(v * k) for d, v in pr.items()})
    groups = []
    for gname, iname, funds in GROUPS:
        fl = {c: flows(data[c]) for c, _, _ in funds}
        groups.append({"name": gname, "codes": [c for c, _, _ in funds],
                       "v": [[fl[c].get(d) for d in X] for c, _, _ in funds],
                       "idx": {"name": idx[iname][0], "v": ma5(idx[iname][1], X)}})
    full = {"updated": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ"), "unit": "億円", "src": SRC, "err": ERR,
            "x": X, "groups": groups}
    dump = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))
    (ROOT / "etf_flow.json").write_text(dump(full), encoding="utf-8")
    out = ROOT / "etf_flow"
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("etfflow-*.json"):
        f.unlink()
    n = len(X)
    for e in range(n - DOCS, n):
        s = slice(max(0, e + 1 - SPAN), e + 1)
        doc = {"kind": "etfflow", "title": "ETFの設定・交換金額（日経225型・TOPIX型）", "date": X[e], "unit": "億円", "src": SRC,
               "x": X[s], "groups": [{"name": g["name"], "codes": g["codes"], "v": [v[s] for v in g["v"]],
                                      "idx": {"name": g["idx"]["name"], "v": g["idx"]["v"][s]}} for g in groups]}
        (out / f"etfflow-{X[e].replace('-', '')}.json").write_text(dump(doc), encoding="utf-8")
    print("latest:", X[-1], [(g["name"], [v[-1] for v in g["v"]]) for g in groups], "err:", ERR)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # 失敗の理由を残す（Actionsのログが見られない場合の手がかり）
        (ROOT / "etf_flow_error.txt").write_text(
            datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ ") + repr(e)[:500], encoding="utf-8")
        print("ERROR", repr(e))
        sys.exit(1)
