"""JPX「プログラム売買に係る現物株式の売買及び裁定取引に係る現物ポジション」（日次のExcel）を集める。（まず中身の確認用）"""
import re, io, json, pathlib, datetime
import requests, xlrd

ROOT = pathlib.Path(__file__).resolve().parent.parent / "data"
PAGE = "https://www.jpx.co.jp/markets/statistics-equities/program/index.html"
H = {"User-Agent": "Mozilla/5.0"}

page = requests.get(PAGE, headers=H, timeout=60).content.decode("utf-8", "ignore")
links = re.findall(r'href="([^"]+?/(\d{6})\.xls)"', page)
log = [f"links: {len(links)} {[d for _, d in links]}"]
for href, d in links[:2]:
    url = href if href.startswith("http") else "https://www.jpx.co.jp" + href
    wb = xlrd.open_workbook(file_contents=requests.get(url, headers=H, timeout=60).content)
    for sh in wb.sheets():
        log.append(f"== {d} sheet={sh.name} rows={sh.nrows} cols={sh.ncols}")
        for r in range(min(sh.nrows, 70)):
            cells = [(c, sh.cell_value(r, c)) for c in range(sh.ncols) if sh.cell_value(r, c) not in ("", None)]
            if cells:
                log.append(f"{r}: " + " | ".join(f"{c}={str(v)[:28]}" for c, v in cells))
(ROOT / "jpx_program_probe.txt").write_text("\n".join(log), encoding="utf-8")
