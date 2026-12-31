"""NY市場の売買代金（米国株の現物、Tape A/B/C別）とNYダウ終値を集める。

出典: Cboe Exchange, Inc. "Historical Market Volume"（年ごとのCSV）
      NYダウ終値は FRED の DJIA 系列
出力: data/us_volume.json            直近500取引日ぶんの元データ
      data/us_volume/usvol-YYYYMMDD.json  配信ボックス「集計データ」用（直近5取引日ぶん、各250日のグラフ）
"""
import csv, io, json, pathlib, sys, time, datetime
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


ERR = []


def _fred(start):
    r = requests.get(FRED.format(d=start), headers={"User-Agent": "python-requests"}, timeout=90)
    r.raise_for_status()
    out = {}
    for line in r.text.strip().splitlines()[1:]:
        d, _, v = line.partition(",")
        try:
            out[d] = round(float(v))
        except ValueError:
            pass
    return out


def _yahoo(start):
    r = requests.get("https://query1.finance.yahoo.com/v8/finance/chart/%5EDJI?range=2y&interval=1d", headers=H, timeout=60)
    r.raise_for_status()
    res = r.json()["chart"]["result"][0]
    out = {}
    for t, c in zip(res["timestamp"], res["indicators"]["quote"][0]["close"]):
        if c is not None:  # 取引開始時刻(米東部)のUNIX時刻。UTCの日付が取引日
            out[datetime.datetime.utcfromtimestamp(t).strftime("%Y-%m-%d")] = round(c)
    return out


def _stooq(start):
    r = requests.get("https://stooq.com/q/d/l/?s=^dji&i=d", headers=H, timeout=60)
    r.raise_for_status()
    out = {}
    for row in csv.DictReader(io.StringIO(r.text)):
        out[row["Date"]] = round(float(row["Close"]))
    return out


def fred_dow(start):
    for name, fn in (("fred", _fred), ("yahoo", _yahoo), ("stooq", _stooq)):
        try:
            out = fn(start)
            if len(out) > 100:
                print(f"dow from {name}: {len(out)} days")
                return out, name
            ERR.append(f"{name}: only {len(out)} rows")
        except Exception as e:  # ダウが取れなくても売買代金は保存する
            ERR.append(f"{name}: {e!r}"[:200])
    print("dow errors:", ERR)
    return {}, None


OCC = "https://marketdata.theocc.com/daily-volume-statistics?reportDate={d}&format=csv"


def occ_months(months):
    """OCCの日次取引枚数（オプション）。{日付: (個別株・ETF, 指数ほか)} 単位は万枚"""
    out = {}
    for ym in months:
        y, m = int(ym[:4]), int(ym[4:])
        last = (datetime.date(y + (m == 12), m % 12 + 1, 1) - datetime.timedelta(days=1)).strftime("%Y%m%d")
        try:
            r = requests.get(OCC.format(d=last), headers=H, timeout=60)
            r.raise_for_status()
            n = 0
            for row in csv.reader(io.StringIO(r.text)):
                if row and row[0].startswith("Daily Futures"):
                    break  # 2つ目の表（先物）は使わない
                if len(row) >= 3 and len(row[0]) == 10 and row[0][2] == "/":
                    mm, dd, yy = row[0].split("/")
                    out[f"{yy}-{mm}-{dd}"] = (round(int(row[1].replace(",", "")) / 1e4), round(int(row[2].replace(",", "")) / 1e4))
                    n += 1
            if not n:
                ERR.append(f"occ {ym}: no rows")
        except Exception as e:
            ERR.append(f"occ {ym}: {e!r}"[:200])
        time.sleep(1)
    print(f"occ: {len(out)} days from {len(months)} months")
    return out


def main():
    y = datetime.datetime.utcnow().year
    days = {}
    for yy in (y - 2, y - 1, y):
        days.update(cboe_year(yy))
    if len(days) < SPAN:
        sys.exit("Cboeのデータが足りません")
    X = sorted(days)[-KEEP:]
    dow, dow_src = fred_dow(X[0])
    old_path = ROOT / "us_volume.json"
    old, oldopt = {}, {}
    if old_path.exists():  # 以前に取れていたダウの値は残す
        try:
            j = json.loads(old_path.read_text(encoding="utf-8"))
            old = {d: v for d, v in zip(j["x"], j["dow"]) if v is not None}
            if "opt" in j:
                oldopt = {d: (e, i) for d, e, i in zip(j["x"], j["opt"]["eq"], j["opt"]["ix"]) if e is not None}
        except Exception:
            pass
    need = X[-(SPAN + DOCS):]
    months = sorted({d[:4] + d[5:7] for d in need if d not in oldopt} | {X[-1][:4] + X[-1][5:7]})
    opt = dict(oldopt)
    opt.update(occ_months(months))
    bn = lambda v: round(v / 1e9, 2)
    full = {
        "updated": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ"),
        "unit": "10億ドル", "src": SRC, "dow_src": dow_src, "dow_err": ERR, "x": X,
        "a": [bn(days[d][0]) for d in X], "b": [bn(days[d][1]) for d in X], "c": [bn(days[d][2]) for d in X],
        "dow": [dow.get(d, old.get(d)) for d in X],
        "opt": {"unit": "万枚", "src": "OCC（The Options Clearing Corporation）Daily Volume Statistics",
                "eq": [opt[d][0] if d in opt else None for d in X], "ix": [opt[d][1] if d in opt else None for d in X]},
    }
    old_path.write_text(json.dumps(full, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    out = ROOT / "us_volume"
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("usvol-*.json"):
        f.unlink()
    n = len(X)
    for e in range(n - DOCS, n):
        s = slice(max(0, e + 1 - SPAN), e + 1)
        doc = {"kind": "usvol", "title": "NY市場の売買代金とオプション取引枚数", "date": X[e], "unit": "10億ドル", "src": SRC,
               "x": X[s], "a": full["a"][s], "b": full["b"][s], "c": full["c"][s], "dow": full["dow"][s],
               "opt": {"unit": "万枚", "src": full["opt"]["src"], "eq": full["opt"]["eq"][s], "ix": full["opt"]["ix"][s]}}
        (out / f"usvol-{X[e].replace('-', '')}.json").write_text(
            json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("latest:", X[-1], "total", round(full["a"][-1] + full["b"][-1] + full["c"][-1], 2), "dow", full["dow"][-1])


if __name__ == "__main__":
    main()
