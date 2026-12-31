#!/usr/bin/env python3
"""Who pays for direct USDT transfers on TRON: random blocks of the named days, totals only.

  python3 transfer_study.py 2026-12-22 2026-12-29 --blocks 480   -> data/transfers.json

`full fee` means that the sender burned TRX for all the energy of the transfer. Wallet addresses are counted, never saved.
"""
import argparse, concurrent.futures, datetime as dt, json, random

import burn_share as b

USDT = "41a614f803b6fd780986a42c78ec9c7f77e6ded13c"
NEW_HOLDER = 100_000  # A transfer to an address without USDT uses about 130,000 energy, any other about 64,000.


def read_block(number):
    block = b.request(b.NODE + "/wallet/getblockbynum", {"num": number})
    receipts = {info["id"]: info.get("receipt", {}) for info in b.request(b.NODE + "/wallet/gettransactioninfobyblocknum", {"num": number})}
    rows = []
    for tx in block.get("transactions", []):
        value = tx["raw_data"]["contract"][0]["parameter"]["value"]
        data = value.get("data", "")
        if value.get("contract_address") != USDT or not data.startswith("a9059cbb"):
            continue
        receipt = receipts[tx["txID"]]
        if receipt.get("result") == "SUCCESS":
            rows.append((value["owner_address"], int(data[72:136] or "0", 16) / 1e6, receipt.get("energy_usage_total", 0), receipt.get("energy_usage", 0), receipt.get("energy_fee", 0)))
    return rows


def totals(blocks, blocks_in_day):
    rows = [r for block in blocks for r in block]
    full = [r for r in rows if r[4] and not r[3]]
    per_day = lambda part: int(round(len(part) * blocks_in_day / len(blocks), -3))
    share = lambda part: 100 * sum(1 for r in part if r[4] and not r[3]) / max(1, len(part))
    dice, spread = random.Random(1), []
    for _ in range(1000):
        spread.append(share([r for block in dice.choices(blocks, k=len(blocks)) for r in block]))
    spread.sort()
    return {"blocks_read": len(blocks), "transfers_read": len(rows), "full_fee_pct": round(share(rows), 1),
            "full_fee_pct_95": [round(spread[25], 1), round(spread[974], 1)], "senders_burning_in_sample": len({r[0] for r in rows if r[4]}),
            "transfers_per_day": per_day(rows), "full_fee_per_day": per_day(full), "under_10_usdt_per_day": per_day([r for r in rows if r[1] < 10]),
            "full_fee_to_address_without_usdt_per_day": per_day([r for r in full if r[2] > NEW_HOLDER])}


def study(day, blocks):
    head = b.request(b.NODE + "/wallet/getnowblock", {})["block_header"]["raw_data"]
    head = {"number": head["number"] - 40, "timestamp": head["timestamp"] - 120_000}
    start = b.milliseconds(day)
    first, last = b.first_block(start, head), b.first_block(start + 86_400_000, head)
    step, dice = (last - first) / blocks, random.Random(7)
    picks = [first + int(step * n + dice.random() * step) for n in range(blocks)]
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        return totals(list(pool.map(read_block, picks)), last - first)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("days", nargs="+", type=dt.date.fromisoformat)
    parser.add_argument("--blocks", type=int, default=480)
    options = parser.parse_args()
    result = {}
    for day in options.days:
        result[day.isoformat()] = study(day, options.blocks)
        print(day, result[day.isoformat()], flush=True)
    (b.ROOT / "data/transfers.json").write_text(json.dumps(result, indent=1) + "\n")
