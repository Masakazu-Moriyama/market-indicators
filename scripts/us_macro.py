"""CFTCの建玉明細（シカゴの円建て日経先物・円先物）と、米国債の入札結果（2年・10年・30年）を集める。

出典: CFTC Commitments of Traders（Public Reporting Environment の公開API）
      U.S. Treasury TreasuryDirect（入札結果の公開API）
出力: data/cftc_cot.json      直近60週ぶん
      data/ust_auctions.json  直近の入札（年限ごとに12回ぶん）
"""
import json, pathlib, sys, datetime
import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent / "data"
H = {"User-Agent": "Mozilla/5.0"}
COT = "https://publicreporting.cftc.gov/resource/{ds}.json"
MARKETS = {"240743": "日経平均先物（シカゴ・円建て）", "097741": "円先物（シカゴ）"}
UST = "https://www.treasurydirect.gov/TA_WS/securities/auctioned"
TERMS = ("2-Year", "10-Year", "30-Year")
now = lambda: datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ")


def num(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def cot():
    out = {"updated": now(), "src": "CFTC Commitments of Traders", "err": [], "markets": {}}
    for code, name in MARKETS.items():
        m = {"name": name, "weeks": []}
        try:
            # Legacy（先物のみ）: 大口投機筋＝Non-Commercial、実需筋＝Commercial
            r = requests.get(COT.format(ds="6dca-aqww"), headers=H, timeout=60, params={
                "cftc_contract_market_code": code, "$order": "report_date_as_yyyy_mm_dd DESC", "$limit": 60})
            r.raise_for_status()
            rows = r.json()
            if rows:
                m["market_name"] = rows[0].get("market_and_exchange_names")
                m["keys"] = sorted(rows[0].keys())[:200]
            for x in rows:
                m["weeks"].append({
                    "date": (x.get("report_date_as_yyyy_mm_dd") or "")[:10],
                    "oi": num(x.get("open_interest_all")),
                    "nc_long": num(x.get("noncomm_positions_long_all")), "nc_short": num(x.get("noncomm_positions_short_all")),
                    "c_long": num(x.get("comm_positions_long_all")), "c_short": num(x.get("comm_positions_short_all")),
                    "nr_long": num(x.get("nonrept_positions_long_all")), "nr_short": num(x.get("nonrept_positions_short_all")),
                })
            m["weeks"].sort(key=lambda w: w["date"])
        except Exception as e:
            out["err"].append(f"{code}: {e!r}"[:200])
        out["markets"][code] = m
    return out


def ust():
    out = {"updated": now(), "src": "U.S. Treasury TreasuryDirect", "err": [], "terms": {}}
    seen = {}
    for typ in ("Note", "Bond"):
        try:
            r = requests.get(UST, headers=H, timeout=60, params={"format": "json", "type": typ, "pagesize": 250})
            r.raise_for_status()
            rows = r.json()
            if rows and "keys" not in out:
                out["keys"] = sorted(rows[0].keys())
            for x in rows:
                term = x.get("originalSecurityTerm") or x.get("securityTerm") or ""
                if term not in TERMS or not x.get("highYield"):
                    continue
                f = lambda k: float(x[k]) if x.get(k) not in (None, "") else None
                ind, dr, pd_ = (f("indirectBiddersCompetitiveParAwarded"), f("directBiddersCompetitiveParAwarded"),
                                f("primaryDealersCompetitiveParAwarded"))
                tot = sum(v for v in (ind, dr, pd_) if v is not None) or None
                pct = lambda v: round(v / tot * 100, 1) if (v is not None and tot) else None
                seen.setdefault(term, []).append({
                    "auction": (x.get("auctionDate") or x.get("competitiveAuctionCloseDate") or "")[:10],
                    "issue": (x.get("issueDate") or "")[:10],
                    "cusip": x.get("cusip"), "term": x.get("securityTerm"), "reopening": x.get("reopening"),
                    "high_yield": f("highYield"), "coupon": f("interestRate"), "bid_to_cover": f("bidToCoverRatio"),
                    "offering": f("offeringAmount"),
                    "indirect_pct": pct(ind), "direct_pct": pct(dr), "dealer_pct": pct(pd_),
                })
        except Exception as e:
            out["err"].append(f"{typ}: {e!r}"[:200])
    for t in TERMS:
        rows = sorted(seen.get(t, []), key=lambda a: (a["issue"], a["auction"]))[-12:]
        out["terms"][t] = rows
    return out


if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=True)
    a, b = cot(), ust()
    dump = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))
    ok_a = any(m["weeks"] for m in a["markets"].values())
    ok_b = any(b["terms"].values())
    if ok_a or not (ROOT / "cftc_cot.json").exists():
        (ROOT / "cftc_cot.json").write_text(dump(a), encoding="utf-8")
    if ok_b or not (ROOT / "ust_auctions.json").exists():
        (ROOT / "ust_auctions.json").write_text(dump(b), encoding="utf-8")
    print("cot:", {k: len(v["weeks"]) for k, v in a["markets"].items()}, a["err"])
    print("ust:", {k: len(v) for k, v in b["terms"].items()}, b["err"])
    sys.exit(0 if (ok_a and ok_b) else 1)
