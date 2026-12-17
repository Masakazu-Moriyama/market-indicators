"""JPX 投資部門別売買状況（株式・週次、2026/9/29以降の新形式 xlsx）の1ファイルを読む。

1シートに、縦が市場（東証プライム・スタンダード・グロース・二市場）×（株数・金額）、
横が投資部門（各4列：売・買・差引・合計）。金額は千円単位 → 億円に直して保存する。
"""
import os
import re

import openpyxl

# 列の位置（0始まり）→ 投資部門
COLS = {
    3: "self_cash", 7: "self_margin",
    11: "ind_cash", 15: "ind_margin",
    19: "for_corp", 23: "for_ind",
    27: "sec", 31: "trust", 35: "bizco", 39: "othcorp",
    43: "insur", 47: "banks", 51: "trustbk", 55: "othfin",
}
MARKETS = {"プライム": "prime", "スタンダード": "standard", "グロース": "growth", "二市場": "two"}
FILE_RE = re.compile(r"stock_1_w_(\d{4})(\d{2})(\d{2})_(\d{4})(\d{2})(\d{2})\.xlsx$")


def _num(v):
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def parse(path):
    m = FILE_RE.search(os.path.basename(path))
    if not m:
        return None
    y, mo, d, y2, mo2, d2 = m.groups()
    ws = openpyxl.load_workbook(path, data_only=True).worksheets[0]
    # 列見出しの位置が想定どおりか確かめる
    hdr = {c.column - 1: str(c.value or "") for c in ws[6]}
    if "海外" not in "".join(str(c.value or "") for c in ws[4]) or "信託銀行" not in hdr.get(51, ""):
        raise RuntimeError(f"列の並びが想定と違います: {os.path.basename(path)}")
    code = None
    out = {}
    market = None
    for row in ws.iter_rows(min_row=8, values_only=True):
        if row[0] not in (None, ""):
            code = str(row[0]).strip()
        if row[1]:
            name = str(row[1])
            market = next((v for k, v in MARKETS.items() if k in name), None)
        if not market or not row[2] or "金額" not in str(row[2]):
            continue
        rec = {}
        for c, key in COLS.items():
            s, b, n, t = (_num(row[c + i]) if c + i < len(row) else None for i in range(4))
            # 千円 → 億円
            rec[key] = {k: (round(v / 100000, 1) if v is not None else None) for k, v in (("sell", s), ("buy", b), ("net", n), ("total", t))}
        out[market] = rec
    if "two" not in out and "prime" not in out:
        raise RuntimeError(f"金額の行が見つかりません: {os.path.basename(path)}")
    return {
        "s": f"{y}-{mo}-{d}",
        "e": f"{y2}-{mo2}-{d2}",
        "label": f"{int(mo)}/{int(d)}〜{int(mo2)}/{int(d2)}",
        "code": code,
        "file": os.path.basename(path),
        "markets": out,
    }


def group(rec):
    """投資部門をまとめた差引（億円）"""
    g = lambda *ks: round(sum((rec[k]["net"] or 0) for k in ks), 1)
    return {
        "foreign": g("for_corp", "for_ind"),
        "individual": g("ind_cash", "ind_margin"),
        "ind_cash": g("ind_cash"),
        "ind_margin": g("ind_margin"),
        "trust": g("trust"),
        "bizco": g("bizco"),
        "trustbk": g("trustbk"),
        "fin": g("insur", "banks", "trustbk", "othfin"),
        "self": g("self_cash", "self_margin"),
        "othcorp": g("othcorp"),
        "sec": g("sec"),
    }
