"""nikkei225jp.com の表（空売り比率・騰落レシオ・信用残）をヘッドレスChromeで読み、data/n225jp.json に保存する"""
import json, os, datetime as dt
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "n225jp.json")
JST = dt.timezone(dt.timedelta(hours=9))
PAGES = {
    "short": ("https://nikkei225jp.com/data/karauri.php", "空売り比率", 13),
    "adr": ("https://nikkei225jp.com/data/touraku.php", "値上がり", 13),
    "margin": ("https://nikkei225jp.com/data/sinyou.php", "評価損益率", 16),
}
JS = """([key, n]) => [...document.querySelectorAll('table')]
  .map(t => [...t.rows].slice(0, n).map(r => [...r.cells].map(c => c.innerText.replace(/\\s+/g, ' ').trim())))
  .filter(t => t.length > 5 && t[0] && t[0].join('|').includes(key))"""

def main():
    res = {"updatedAt": dt.datetime.now(JST).isoformat(timespec="seconds"), "tables": {}, "errors": {}}
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(locale="ja-JP", timezone_id="Asia/Tokyo",
                            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                       "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
        for name, (url, key, n) in PAGES.items():
            try:
                pg = ctx.new_page()
                pg.goto(url, wait_until="domcontentloaded", timeout=60000)
                tables = []
                for _ in range(6):
                    pg.wait_for_timeout(2500)
                    tables = pg.evaluate(JS, [key, n])
                    if tables:
                        break
                if not tables:
                    raise ValueError("表が見つかりませんでした（タイトル：%s）" % pg.title())
                res["tables"][name] = tables[0]
                pg.close()
                print(name, "OK", len(tables[0]), "行", tables[0][1] if len(tables[0]) > 1 else "")
            except Exception as e:
                res["errors"][name] = str(e)[:300]
                print(name, "エラー:", e)
        b.close()
    res["result"] = "ok" if not res["errors"] else ("partial" if res["tables"] else "error")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(res, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if res["result"] == "error":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
