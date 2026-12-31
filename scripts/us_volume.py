"""NY市場の売買代金（米国株の現物、Tape A/B/C別）とNYダウ終値を集める。

出典: Cboe Exchange, Inc. "Historical Market Volume"（年ごとのCSV）
      NYダウ終値は FRED の DJIA 系列
出力: data/us_volume.json            直近500取引日ぶんの元データ
      data/us_volume/usvol-YYYYMMDD.json  配信ボックス「集計データ」用（直近5取引日ぶん、各250日のグラフ）
"""
import csv, io, json, pathlib, sys, datetime
import requests

CBOE = "https://cdn.cboe.com/resources/us/equities/market-statistics/historical-market-volume/market_history_{y}.csv"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DJIA&cosd={d}"
H = {"User-Agent": "Mozilla/5.0"}
KEEP, SPAN, DOCS = 500, 250, 5
SRC = "Cboe Exchange, Inc.（Historical Market Volume）。NYダウの終値はFRED（S&P Dow Jones Indices LLC）"
ROOT = pathlib.Path(__file__).resolve().parent.parent / "data"


def cboe_year(y):
    r = requests.get(CBOE.format(y=y), headers=H, timeout=120)
    if r.status_code != 200:
        print(f"cboe {y}: HTTP {r.status_code}")
        return {}
    days = {}
    for row in csv.DictReader(io.StringIO(r.text)):
        d = (row.get("Day") or "").strip()
        if len(d) != 10:
            continue
        o = days.setdefault(d, [0.0, 0.0, 0.0])
        for i, k in enumerate(("Tape A Notional", "Tape B Notional", "Tape C Notional")):
            o[i] += float(row[k] or 0)
    print(f"cboe {y}: {len(days)} days")
    return days


def fred_dow(start):
    try:
        r = requests.get(FRED.format(d=start), headers=H, timeout=60)
        r.raise_for_status()
        out = {}
        for line in r.text.strip().splitlines()[1:]:
            d, _, v = line.partition(",")
            try:
                out[d] = round(float(v))
            except ValueError:
                pass
        print(f"fred: {len(out)} days")
        return out
    except Exception as e:  # ダウが取れなくても売買代金は保存する
        print("fred error:", repr(e))
        return {}


def main():
    y = datetime.datetime.utcnow().year
    days = {}
    for yy in (y - 2, y - 1, y):
        days.update(cboe_year(yy))
    if len(days) < SPAN:
        sys.exit("Cboeのデータが足りません")
    X = sorted(days)[-KEEP:]
    dow = fred_dow(X[0])
    old_path = ROOT / "us_volume.json"
    old = {}
    if old_path.exists():  # 以前に取れていたダウの値は残す
        try:
            j = json.loads(old_path.read_text(encoding="utf-8"))
            old = {d: v for d, v in zip(j["x"], j["dow"]) if v is not None}
        except Exception:
            pass
    bn = lambda v: round(v / 1e9, 2)
    full = {
        "updated": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ"),
        "unit": "10億ドル", "src": SRC, "x": X,
        "a": [bn(days[d][0]) for d in X], "b": [bn(days[d][1]) for d in X], "c": [bn(days[d][2]) for d in X],
        "dow": [dow.get(d, old.get(d)) for d in X],
    }
    old_path.write_text(json.dumps(full, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    out = ROOT / "us_volume"
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("usvol-*.json"):
        f.unlink()
    n = len(X)
    for e in range(n - DOCS, n):
        s = slice(max(0, e + 1 - SPAN), e + 1)
        doc = {"kind": "usvol", "title": "NY市場の売買代金（米国株の現物）", "date": X[e], "unit": "10億ドル", "src": SRC,
               "x": X[s], "a": full["a"][s], "b": full["b"][s], "c": full["c"][s], "dow": full["dow"][s]}
        (out / f"usvol-{X[e].replace('-', '')}.json").write_text(
            json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("latest:", X[-1], "total", round(full["a"][-1] + full["b"][-1] + full["c"][-1], 2), "dow", full["dow"][-1])


if __name__ == "__main__":
    main()
