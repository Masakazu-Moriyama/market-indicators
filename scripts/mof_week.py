"""財務省「対外及び対内証券売買契約等の状況（週次・指定報告機関ベース）」の時系列CSVを取得し、
data/mof_week.json に整形して保存する。

出典: 財務省 https://www.mof.go.jp/policy/international_policy/reference/itn_transactions_in_securities/week.csv
単位: 億円。ネットはプラスが取得超（買い越し）、マイナスが処分超（売り越し）。
列: 期間, 対外(株式 取得/処分/ネット, 中長期債 取得/処分/ネット, 小計ネット, 短期債 取得/処分/ネット, 合計ネット),
    対内(同じ並び)
"""
import csv
import datetime as dt
import io
import json
import os
import re
import sys
import unicodedata

import requests

URL = "https://www.mof.go.jp/policy/international_policy/reference/itn_transactions_in_securities/week.csv"
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "mof_week.json")
JST = dt.timezone(dt.timedelta(hours=9))
KEYS = ["stock_acq", "stock_disp", "stock", "bond_acq", "bond_disp", "bond", "sub", "short_acq", "short_disp", "short", "total"]
PERIOD = re.compile(r"^(\d{4})\.(\d{1,2})\.(\d{1,2})~(?:(\d{4})\.)?(\d{1,2})\.(\d{1,2})$")


def num(s):
    s = unicodedata.normalize("NFKC", s or "").replace(",", "").replace(" ", "").strip()
    if s in ("", "-", "—", "−"):
        return None
    s = s.replace("−", "-").replace("△", "-").replace("▲", "-")
    try:
        return float(s)
    except ValueError:
        return None


def main():
    status = {"result": "ok", "msg": ""}
    try:
        r = requests.get(URL, timeout=60, headers={"User-Agent": "Mozilla/5.0 (market-indicators)"})
        r.raise_for_status()
        raw = r.content
        for enc in ("cp932", "utf-8-sig", "utf-8"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise RuntimeError("文字コードを判定できません")

        last_update = ""
        weeks = []
        bad = 0
        for row in csv.reader(io.StringIO(text)):
            joined = unicodedata.normalize("NFKC", "".join(row))
            if not last_update:
                m = re.search(r"最終更新日\s*(\S+)", joined)
                if m:
                    last_update = m.group(1)
            if not row:
                continue
            first = re.sub(r"\s+", "", unicodedata.normalize("NFKC", row[0])).replace("〜", "~").replace("～", "~")
            m = PERIOD.match(first)
            if not m or len(row) < 23:
                continue
            y, mo, d, y2, mo2, d2 = m.groups()
            s = dt.date(int(y), int(mo), int(d))
            ey = int(y2) if y2 else (s.year + 1 if int(mo2) < s.month else s.year)
            e = dt.date(ey, int(mo2), int(d2))
            vals = [num(x) for x in row[1:23]]
            out = dict(zip(KEYS, vals[0:11]))
            inn = dict(zip(KEYS, vals[11:22]))
            for side in (out, inn):
                for k in ("stock", "bond", "short"):
                    a, b, n = side.get(k + "_acq"), side.get(k + "_disp"), side.get(k)
                    if None not in (a, b, n) and abs((a - b) - n) > 2:
                        bad += 1
            weeks.append({"s": s.isoformat(), "e": e.isoformat(), "label": f"{s.month}/{s.day}〜{e.month}/{e.day}", "out": out, "in": inn})

        if not weeks:
            raise RuntimeError("週次データの行が見つかりません（CSVの形式が変わった可能性）")
        weeks.sort(key=lambda w: w["s"])
        if bad:
            status["msg"] = f"取得−処分とネットが合わない値が{bad}件"
        doc = {
            "source": "財務省「対外及び対内証券売買契約等の状況（週次・指定報告機関ベース）」",
            "url": URL,
            "unit": "億円（ネット：＋は取得超＝買い越し、−は処分超＝売り越し）",
            "lastUpdate": last_update,
            "updatedAt": dt.datetime.now(JST).isoformat(timespec="seconds"),
            "count": len(weeks),
            "latest": weeks[-1]["s"],
            "status": status,
            "weeks": weeks,
        }
    except Exception as ex:  # 失敗しても前回のデータは残す
        print("エラー:", ex, file=sys.stderr)
        try:
            with open(OUT, encoding="utf-8") as f:
                doc = json.load(f)
        except Exception:
            doc = {"weeks": []}
        doc["status"] = {"result": "error", "msg": str(ex)[:200], "at": dt.datetime.now(JST).isoformat(timespec="seconds")}
        with open(OUT, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))
        sys.exit(1)

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))
    lw = weeks[-1]
    print(f"保存: {len(weeks)}週 最新 {lw['label']} 対内株式 {lw['in']['stock']} 中長期債 {lw['in']['bond']} 短期債 {lw['in']['short']} 最終更新日 {last_update}")


if __name__ == "__main__":
    main()
