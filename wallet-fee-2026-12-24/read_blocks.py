#!/usr/bin/env python3
"""Read random whole TRON blocks for each UTC hour and keep every USDT transfer. State is private, it holds addresses."""
import concurrent.futures as cf, datetime as dt, json, pathlib, random, sys, threading
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from burn_share import request, NODE, first_block
USDT = "41a614f803b6fd780986a42c78ec9c7f77e6ded13c"
OUT = pathlib.Path(__file__).resolve().parent / "state/blocks.jsonl"
SEED = 20261231
H = 3600_000

def read(job):
    hour, number = job
    block = request(NODE + "/wallet/getblockbynum", {"num": number})
    infos = {i["id"]: i for i in request(NODE + "/wallet/gettransactioninfobyblocknum", {"num": number})}
    stamp = block["block_header"]["raw_data"]["timestamp"]
    rows, bad = [], 0
    for tx in block.get("transactions", []):
        c = tx["raw_data"]["contract"][0]
        v = c["parameter"]["value"]
        if c["type"] == "TransferContract":
            rows.append(["trx", v["owner_address"], v["to_address"], v.get("amount", 0)])
            continue
        d = v.get("data", "")
        if c["type"] != "TriggerSmartContract" or v.get("contract_address") != USDT or not d.startswith("a9059cbb") or len(d) < 136: continue
        info = infos.get(tx["txID"])
        if not info: bad += 1; continue
        r = info.get("receipt", {}); raw = tx["raw_data"]
        rows.append(["usdt", v["owner_address"], "41" + d[32:72], int(d[72:136], 16), raw.get("expiration", 0) - raw.get("timestamp", 0),
                     raw.get("fee_limit", 0), r.get("energy_usage_total", 0), r.get("energy_fee", 0), r.get("result", ""), r.get("net_fee", 0), raw.get("timestamp", 0), tx["txID"]])
    return {"hour": hour, "block": number, "time": stamp, "missing": bad, "rows": rows}

def minutes():
    """All blocks of the 20 minutes around the change."""
    head = request(NODE + "/wallet/getnowblock", {})["block_header"]["raw_data"]
    head = {"number": head["number"] - 40, "timestamp": head["timestamp"] - 120_000}
    middle = int(dt.datetime(2026, 12, 24, 16, tzinfo=dt.timezone.utc).timestamp() * 1000)
    first, last = first_block(middle - 600_000, head), first_block(middle + 600_000, head)
    with cf.ThreadPoolExecutor(8) as pool, open(OUT.parent / "minute.jsonl", "w") as f:
        for r in pool.map(read, [(0, n) for n in range(first, last)]): f.write(json.dumps(r) + "\n")

def main():
    OUT.parent.mkdir(exist_ok=True)
    have = {json.loads(l)["block"] for l in open(OUT)} if OUT.exists() else set()
    head = request(NODE + "/wallet/getnowblock", {})["block_header"]["raw_data"]
    head = {"number": head["number"] - 40, "timestamp": head["timestamp"] - 120_000}
    ms = lambda *a: int(dt.datetime(*a, tzinfo=dt.timezone.utc).timestamp() * 1000)
    first, end = ms(2026, 12, 15), head["timestamp"]
    marks = {}
    for t in range(first, end + 24 * H, 24 * H):
        marks[t] = first_block(min(t, end), head)
    jobs = []
    for t in range(first, end - H, H):
        a = first + (t - first) // (24 * H) * 24 * H
        b = min(a + 24 * H, end)
        n0, n1 = marks[a], marks.get(a + 24 * H, head["number"])
        if b == end: n1 = head["number"]
        lo = n0 + (n1 - n0) * (t - a) / (b - a); hi = n0 + (n1 - n0) * (t + H - a) / (b - a)
        close = ms(2026, 12, 24, 12) <= t < ms(2026, 12, 24, 21)
        dice = random.Random(SEED + t // H)
        for n in dice.sample(range(int(lo) + 1, int(hi)), 45 if close else 6): jobs.append((t, n))
    jobs = [j for j in jobs if j[1] not in have]
    random.Random(1).shuffle(jobs)
    lock = threading.Lock(); print(len(jobs), "blocks", flush=True)
    with open(OUT, "a") as f, cf.ThreadPoolExecutor(8) as pool:
        def one(j):
            try: r = read(j)
            except Exception as e: return str(e)
            with lock: f.write(json.dumps(r) + "\n"); f.flush()
        errs = [e for e in pool.map(one, jobs) if e]
    print("done, errors", len(errs), errs[:3])
if __name__ == "__main__":
    main()
    minutes()
