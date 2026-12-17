"""JPX「投資部門別売買状況」（株式・週次）のExcelを集めて data/jpx_investor.json に整形する。

出典: 日本取引所グループ https://www.jpx.co.jp/markets/statistics-equities/investor-type/index.html
2026年9月29日掲載分から stock_1_w_YYYYMMDD_YYYYMMDD.xlsx（1ファイルに株数・金額、縦が市場・横が投資部門）。
ダウンロードした元ファイルは data/jpx_raw/ に残し、毎回すべて読み直して JSON を作る。
"""
import datetime as dt
import glob
import json
import os
import re
import sys
from urllib.parse import urljoin

import requests

BASE = "https://www.jpx.co.jp/markets/statistics-equities/investor-type/index.html"
ROOT = os.path.join(os.path.dirname(__file__), "..")
RAW = os.path.join(ROOT, "data", "jpx_raw")
OUT = os.path.join(ROOT, "data", "jpx_investor.json")
JST = dt.timezone(dt.timedelta(hours=9))
UA = {"User-Agent": "Mozilla/5.0 (market-indicators)"}
FILE_RE = re.compile(r"stock_1_w_(\d{8})_(\d{8})\.xlsx$")


def get(url):
    r = requests.get(url, headers=UA, timeout=60)
    r.raise_for_status()
    return r


def discover():
    """一覧ページと、同じフォルダの年別ページから xlsx のリンクを集める"""
    links = {}
    html = get(BASE).text
    pages = [BASE]
    for href in re.findall(r'href="([^"]+)"', html):
        u = urljoin(BASE, href)
        if "/investor-type/" in u and u.endswith(".html") and u not in pages and "index.html" not in u.split("/investor-type/")[1]:
            pages.append(u)
    for p in pages[:20]:
        try:
            h = html if p == BASE else get(p).text
        except Exception as ex:
            print("一覧ページを読めず:", p, ex, file=sys.stderr)
            continue
        for href in re.findall(r'href="([^"]+\.xlsx)"', h):
            u = urljoin(p, href)
            m = FILE_RE.search(u)
            if m:
                links[m.group(1)] = u
    return links


def dump(path, limit_rows=80):
    import openpyxl

    wb = openpyxl.load_workbook(path, data_only=True)
    out = []
    for ws in wb.worksheets:
        out.append(f"### sheet {ws.title} {ws.max_row}x{ws.max_column}")
        for r, row in enumerate(ws.iter_rows(values_only=True), 1):
            if r > limit_rows:
                break
            cells = ["" if v is None else str(v).replace("\n", "/") for v in row]
            while cells and cells[-1] == "":
                cells.pop()
            if cells:
                out.append(f"{r}: " + " | ".join(cells))
    return "\n".join(out)


def main():
    os.makedirs(RAW, exist_ok=True)
    status = {"result": "ok", "msg": ""}
    try:
        links = discover()
        if not links:
            raise RuntimeError("週次Excelのリンクが見つかりません（ページの形式が変わった可能性）")
        got = 0
        for start, url in sorted(links.items()):
            dest = os.path.join(RAW, os.path.basename(url))
            if os.path.exists(dest):
                continue
            with open(dest, "wb") as f:
                f.write(get(url).content)
            got += 1
        files = sorted(glob.glob(os.path.join(RAW, "stock_1_w_*.xlsx")))
        latest = files[-1]
        with open(os.path.join(RAW, "latest_dump.txt"), "w", encoding="utf-8") as f:
            f.write(dump(latest))
        weeks = []
        try:
            from jpx_parse import parse  # 解析は別ファイル（形式確認後に追加）

            for p in files:
                w = parse(p)
                if w:
                    weeks.append(w)
        except ImportError:
            pass
        weeks.sort(key=lambda w: w["s"])
        doc = {
            "source": "日本取引所グループ「投資部門別売買状況」（株式・週次）",
            "url": BASE,
            "updatedAt": dt.datetime.now(JST).isoformat(timespec="seconds"),
            "files": [os.path.basename(p) for p in files],
            "newFiles": got,
            "count": len(weeks),
            "latest": weeks[-1]["s"] if weeks else None,
            "status": status,
            "weeks": weeks,
        }
    except Exception as ex:
        print("エラー:", ex, file=sys.stderr)
        try:
            doc = json.load(open(OUT, encoding="utf-8"))
        except Exception:
            doc = {"weeks": []}
        doc["status"] = {"result": "error", "msg": str(ex)[:200], "at": dt.datetime.now(JST).isoformat(timespec="seconds")}
        json.dump(doc, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        sys.exit(1)
    json.dump(doc, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"保存: ファイル{len(doc['files'])}件（新規{got}） 週{len(weeks)}件 最新 {doc['latest']}")


if __name__ == "__main__":
    main()
