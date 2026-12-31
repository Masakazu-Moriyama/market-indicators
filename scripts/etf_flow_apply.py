"""検索で確認できた先物の清算値段（fills）を足して、集計データ用のファイルを作り直す。

使い方:
  python scripts/etf_flow_apply.py --gaps  [--fills fills.json]      抜けている営業日を1行ずつ表示
  python scripts/etf_flow_apply.py --fills fills.json --out outdir   outdir に etfflow-YYYYMMDD.json を作る

fills.json の形: {"2027-01-05": {"nk": 61210, "tpx": 3993.5, "src": "確認したページのURL"}, ...}
JPXの清算値段CSVから取れている日は、fills より JPX の値を優先する。値を推計で埋めることはしない。
"""
import argparse, json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import etf_flow as E

ap = argparse.ArgumentParser()
ap.add_argument("--gaps", action="store_true")
ap.add_argument("--fills")
ap.add_argument("--out")
a = ap.parse_args()

settle = {}
if a.fills:
    for d, v in json.loads(pathlib.Path(a.fills).read_text(encoding="utf-8")).items():
        if isinstance(v, dict) and isinstance(v.get("nk"), (int, float)) and isinstance(v.get("tpx"), (int, float)) \
                and 10000 < v["nk"] < 200000 and 500 < v["tpx"] < 20000 and v.get("src"):
            settle[d] = v
        else:
            print("skip invalid fill:", d, file=sys.stderr)
settle.update(E.load_settle())
full = json.loads((E.ROOT / "etf_flow.json").read_text(encoding="utf-8"))
if a.gaps:
    for d in E.fut_gaps(full["x"], settle):
        print(d)
    sys.exit(0)
if not a.out:
    sys.exit("--out が必要です")
out = pathlib.Path(a.out)
out.mkdir(parents=True, exist_ok=True)
for f in sorted((E.ROOT / "etf_flow").glob("etfflow-*.json")):
    doc = E.apply_futures(json.loads(f.read_text(encoding="utf-8")), settle)
    (out / f.name).write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("wrote", f.name, [g["idx"]["name"] for g in doc["groups"]])
