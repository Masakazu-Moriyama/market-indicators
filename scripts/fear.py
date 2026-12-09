"""恐怖指数の材料（日経平均VI・CNN Fear & Greed）を取得して data/fear.json に保存する"""
import io, json, os, datetime as dt
import pandas as pd
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "fear.json")
JST = dt.timezone(dt.timedelta(hours=9))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"}
KEEP_DAYS = 45


def vi_nikkei():
    """日経の公式CSV（日経平均VI 日次）"""
    url = "https://indexes.nikkei.co.jp/nkave/historical/nikkei_stock_average_vi_daily_jp.csv"
    r = requests.get(url, headers=UA, timeout=30)
    r.raise_for_status()
    df = pd.read_csv(io.StringIO(r.content.decode("shift_jis", errors="ignore")))
    df = df[df.iloc[:, 0].astype(str).str.match(r"\d{4}/\d{1,2}/\d{1,2}")]
    out = []
    for d, c in zip(df.iloc[:, 0], df.iloc[:, 1]):
        y, m, dd = [int(x) for x in str(d).split("/")]
        out.append({"date": f"{y:04d}/{m:02d}/{dd:02d}", "vi": round(float(str(c).replace(",", "")), 2)})
    return out


def vi_stockmarketdata():
    """予備：stock-marketdata.com の表"""
    r = requests.get("https://stock-marketdata.com/vi.html", headers=UA, timeout=30)
    r.raise_for_status()
    r.encoding = r.apparent_encoding
    out = []
    for t in pd.read_html(io.StringIO(r.text)):
        cols = [str(c) for c in t.columns]
        if not any("終値" in c for c in cols):
            continue
        dcol = t.columns[0]
        ccol = t.columns[[i for i, c in enumerate(cols) if "終値" in c][0]]
        for d, c in zip(t[dcol], t[ccol]):
            try:
                ds = pd.to_datetime(str(d).replace("年", "/").replace("月", "/").replace("日", ""))
                out.append({"date": ds.strftime("%Y/%m/%d"), "vi": round(float(str(c).replace(",", "")), 2)})
            except Exception:
                pass
        if out:
            break
    if not out:
        raise ValueError("VIの表が見つかりませんでした")
    return out


def cnn():
    start = (dt.datetime.now(JST) - dt.timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    h = dict(UA, Referer="https://edition.cnn.com/", Origin="https://edition.cnn.com", Accept="application/json")
    r = requests.get(f"https://production.dataviz.cnn.io/index/fearandgreed/graphdata/{start}", headers=h, timeout=30)
    r.raise_for_status()
    data = r.json()["fear_and_greed_historical"]["data"]
    out = {}
    for p in data:
        d = dt.datetime.fromtimestamp(p["x"] / 1000, dt.timezone.utc).strftime("%Y/%m/%d")  # 米国の日付
        out[d] = {"date": d, "score": round(float(p["y"]), 1), "rating": p.get("rating")}
    return list(out.values())


def main():
    now = dt.datetime.now(JST)
    cutoff = (now - dt.timedelta(days=KEEP_DAYS)).strftime("%Y/%m/%d")
    res = {"updatedAt": now.isoformat(timespec="seconds"), "vi": [], "cnn": [], "source": {}, "errors": {}}
    for name, f in (("日経公式CSV", vi_nikkei), ("stock-marketdata.com", vi_stockmarketdata)):
        try:
            rows = [x for x in f() if x["date"] >= cutoff]
            if rows:
                res["vi"] = sorted(rows, key=lambda x: x["date"])
                res["source"]["vi"] = name
                break
        except Exception as e:
            res["errors"]["vi_" + name] = str(e)[:200]
    try:
        res["cnn"] = sorted([x for x in cnn() if x["date"] >= cutoff], key=lambda x: x["date"])
        res["source"]["cnn"] = "CNN dataviz"
    except Exception as e:
        res["errors"]["cnn"] = str(e)[:200]
    res["result"] = "ok" if res["vi"] and res["cnn"] else ("partial" if res["vi"] or res["cnn"] else "error")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(res, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(res["result"], "VI", len(res["vi"]), res["source"].get("vi"), "/ CNN", len(res["cnn"]), res["errors"])
    if res["result"] == "error":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
