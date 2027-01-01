#!/usr/bin/env python3
"""TRX burned to send USDT in one month: ten random blocks of every hour, fees from the receipts.

  python3 month_report.py read 2026-12 --state FOLDER              read the blocks of all finished days, can be stopped and started again
  python3 month_report.py build 2026-12 --state FOLDER             write data/2026-12/ from the saved blocks, without network
  python3 month_report.py hour 2026-12-10T14 --state FOLDER        read one hour block by block
  python3 month_report.py check 2026-12 --state FOLDER             the estimate against the hours that were read whole

Public nodes keep receipts for about 30 days, so a month is read while it runs or right after it.
Wallet addresses stay in the state folder, as short hashes. They are never published.
"""
import argparse, concurrent.futures, csv, datetime as dt, gzip, hashlib, json, math, pathlib, random, sys, threading, time, urllib.error, urllib.request

import burn_share as b

USDT = "41a614f803b6fd780986a42c78ec9c7f77e6ded13c"
TRANSFER = "a9059cbb"
PER_HOUR = 10
HOUR = 3_600_000
SPARE = "https://api.zan.top/tron-mainnet"  # Only for receipts that the first node has already dropped.
Z = 1.96

lock, turn = threading.Lock(), {b.NODE: [0.0, 0.08], SPARE: [0.0, 1.0]}


def ask(node, path, body, tries=9):
    """One request with a fixed pace for each node. A refusal slows down all threads."""
    for attempt in range(tries):
        with lock:
            at = max(time.time(), turn[node][0])
            turn[node][0] = at + turn[node][1]
        time.sleep(max(0, at - time.time()))
        try:
            call = urllib.request.Request(node + "/wallet/" + path, json.dumps(body).encode(),
                                          {"Content-Type": "application/json", "Accept-Encoding": "gzip", "User-Agent": "tron-burn-share/1.0"})
            with urllib.request.urlopen(call, timeout=40, context=b.TLS) as answer:
                raw = answer.read()
            found = json.loads(gzip.decompress(raw) if answer.headers.get("Content-Encoding") == "gzip" else raw)
            if isinstance(found, dict) and (not found or "Error" in found or "error" in found):
                raise ValueError(f"{path} {body}: {str(found)[:150]}")
            return found
        except (OSError, ValueError, EOFError) as error:
            last = error
            wait = min(90, 2 ** attempt)
            if isinstance(error, urllib.error.HTTPError) and error.code in (403, 429):
                with lock:
                    turn[node][0] = max(turn[node][0], time.time() + wait)
            else:
                time.sleep(wait)
    raise last


def get_block(number):
    """A node that no longer has a block can answer with another one."""
    block = ask(b.NODE, "getblockbynum", {"num": number})
    if block["block_header"]["raw_data"].get("number") != number:
        raise ValueError(f"asked for block {number}, got {block['block_header']['raw_data'].get('number')}")
    return block


def block_time(number):
    return get_block(number)["block_header"]["raw_data"]["timestamp"]


def first_at(moment, guess):
    """The first block at or after a moment. Blocks come every 3 seconds, and a few are missing."""
    below, number = None, guess  # `below` is the last block known to be earlier.
    while True:
        step = math.ceil((moment - block_time(number)) / 3000)
        if step > 0:
            below, number = number, number + step
        elif number - 1 == below or block_time(number - 1) < moment:
            return number
        else:
            number = max(number + min(step, -1), (below or 0) + 1)


def read_block(number):
    block = get_block(number)
    txs = block.get("transactions", [])
    infos = ask(b.NODE, "gettransactioninfobyblocknum", {"num": number})
    if len(infos) != len(txs):
        infos = ask(SPARE, "gettransactioninfobyblocknum", {"num": number})
    receipts = {info["id"]: info.get("receipt", {}) for info in infos}
    if set(receipts) != {tx["txID"] for tx in txs}:
        raise ValueError(f"block {number}: {len(infos)} receipts for {len(txs)} transactions")
    return count_block(number, block["block_header"]["raw_data"]["timestamp"], txs, receipts)


def count_block(number, moment, txs, receipts):
    """What one block adds. `burns` has one line for each plain USDT transfer that burned TRX for energy."""
    out = {"n": number, "t": moment, "energy_all": 0, "fee_all": 0, "ok": 0, "failed": 0, "net_ok": 0, "net_failed": 0, "burns": []}
    for tx in txs:
        receipt = receipts[tx["txID"]]
        fee = receipt.get("energy_fee", 0)
        out["energy_all"] += receipt.get("energy_usage_total", 0)
        out["fee_all"] += fee
        value = tx["raw_data"]["contract"][0]["parameter"]["value"]
        if value.get("contract_address") != USDT or not value.get("data", "").startswith(TRANSFER):
            continue
        good = receipt.get("result") == "SUCCESS"
        out["ok" if good else "failed"] += 1
        out["net_ok" if good else "net_failed"] += receipt.get("net_fee", 0)
        if fee:
            sender = hashlib.sha256(value["owner_address"].encode()).hexdigest()[:16]
            out["burns"].append([int(good), receipt.get("energy_usage_total", 0), receipt.get("energy_usage", 0), fee, sender])
    return out


def hour_name(moment):
    return dt.datetime.fromtimestamp(moment / 1000, dt.timezone.utc).strftime("%Y-%m-%dT%H")


def month_days(month):
    first = dt.date.fromisoformat(month + "-01")
    return [first + dt.timedelta(n) for n in range(31) if (first + dt.timedelta(n)).month == first.month]


def lines(path):
    """The saved blocks. A line cut off by a stop is left out and read again."""
    out = {}
    if path.exists():
        for line in path.read_text().splitlines():
            try:
                item = json.loads(line)
                out[item["n"]] = item
            except ValueError:
                pass
    return out


def fetch(numbers, path):
    have = lines(path)
    todo = [n for n in numbers if n not in have]
    started, broken = time.time(), 0
    with open(path, "a") as out, concurrent.futures.ThreadPoolExecutor(4) as pool:
        out.write("\n")
        for done, job in enumerate(concurrent.futures.as_completed([pool.submit(read_block, n) for n in todo]), 1):
            try:
                out.write(json.dumps(job.result(), separators=(",", ":")) + "\n")
                out.flush()
            except Exception as error:
                broken += 1
                print("not read:", error, file=sys.stderr, flush=True)
            if done % 250 == 0:
                print(f"{done} of {len(todo)} blocks, {time.time() - started:.0f} s", flush=True)
    if broken:
        raise SystemExit(f"{broken} blocks could not be read, start again")


def picks(hour, first, end):
    return sorted(random.Random("tron-burn-share " + hour).sample(range(first, end), PER_HOUR))


def read(month, state, until=None):
    state.mkdir(parents=True, exist_ok=True)
    path = state / "hours.json"
    hours = json.loads(path.read_text()) if path.exists() else {}
    head = ask(b.NODE, "getnowblock", {})["block_header"]["raw_data"]
    now = head["timestamp"] - 120_000
    days = [d for d in month_days(month) if b.milliseconds(d) + 86_400_000 <= now and (until is None or d <= until)]
    for day in days:
        for n in range(25):
            moment = b.milliseconds(day) + n * HOUR
            if hour_name(moment) not in hours:
                before = hours.get(hour_name(moment - HOUR))
                hours[hour_name(moment)] = first_at(moment, before + 1200 if before else head["number"] - (head["timestamp"] - moment) // 3000)
        path.write_text(json.dumps(hours, indent=0))
        names = [hour_name(b.milliseconds(day) + n * HOUR) for n in range(25)]
        fetch([p for a, z in zip(names, names[1:]) for p in picks(a, hours[a], hours[z])], state / "blocks.jsonl")
        print(day, "read", flush=True)


def read_hour(name, state):
    moment = int(dt.datetime.strptime(name, "%Y-%m-%dT%H").replace(tzinfo=dt.timezone.utc).timestamp() * 1000)
    head = ask(b.NODE, "getnowblock", {})["block_header"]["raw_data"]
    first = first_at(moment, head["number"] - (head["timestamp"] - moment) // 3000)
    fetch(range(first, first_at(moment + HOUR, first + 1200)), state / f"hour-{name}.jsonl")


class Sample:
    """Random blocks in groups, one group for each hour. Sums count each hour by its number of blocks."""

    def __init__(self, groups):
        self.groups = groups  # [(blocks in the hour, [block, ...]), ...]

    def total(self, value):
        """The sum over the whole period and its standard error."""
        total = spread = 0
        for size, blocks in self.groups:
            values = [value(block) for block in blocks]
            mean = sum(values) / len(values)
            total += size * mean
            spread += size * (size - len(values)) * sum((v - mean) ** 2 for v in values) / (len(values) - 1) / len(values)
        return total, math.sqrt(spread)

    def ratio(self, top, bottom):
        """One sum divided by another, and its standard error by linearisation."""
        below = self.total(bottom)[0]
        share = self.total(top)[0] / below
        return share, self.total(lambda block: top(block) - share * bottom(block))[1] / below

    def median(self, values):
        """The middle value of a list in each block, and the 95% range by Woodruff's method."""
        weighted = sorted((value, size / len(blocks)) for size, blocks in self.groups for block in blocks for value in values(block))
        whole = sum(weight for _, weight in weighted)

        def at(part):
            running = 0
            for value, weight in weighted:
                running += weight
                if running >= part * whole:
                    return value
            return weighted[-1][0]
        middle = at(0.5)
        error = self.ratio(lambda block: sum(v <= middle for v in values(block)), lambda block: len(values(block)))[1]
        return middle, [at(0.5 - Z * error), at(0.5 + Z * error)]


def good(block):
    return [burn for burn in block["burns"] if burn[0]]


def fees(block):
    return sum(burn[3] for burn in good(block)) / 1e6


def number(pair, digits=0, scale=1):
    """An estimate with its 95% margin."""
    value, error = pair
    return {"value": round(value * scale, digits) if digits else round(value * scale), "margin": round(Z * error * scale, digits) if digits else round(Z * error * scale)}


def largest(blocks, count):
    burned = {}
    for block in blocks:
        for burn in good(block):
            burned[burn[4]] = burned.get(burn[4], 0) + burn[3]
    return set(sorted(burned, key=lambda sender: (-burned[sender], sender))[:count])


def top_share(sample, count):
    """The part of the largest senders in the sample, and the same with senders chosen in one half and counted in the other."""
    def share(part, senders):
        return part.ratio(lambda block: sum(burn[3] for burn in good(block) if burn[4] in senders) / 1e6, fees)
    whole = share(sample, largest([block for _, blocks in sample.groups for block in blocks], count))
    halves = [Sample([(size, blocks[n::2]) for size, blocks in sample.groups]) for n in (0, 1)]
    crossed = [share(halves[1 - n], largest([block for _, blocks in halves[n].groups for block in blocks], count))[0] for n in (0, 1)]
    return {**number(whole, 1, 100), "other_half": round(100 * sum(crossed) / 2, 1)}


def rented(sample, names, prices):
    """The energy burned by plain transfers in the hours with a public price of ours, at the price of each hour."""
    pairs = [(group, prices[name]) for name, group in zip(names, sample.groups) if name in prices]
    part = Sample([(size, [{**block, "sun": sun} for block in blocks]) for (size, blocks), sun in pairs])
    known = [name for name in names if name in prices]
    burned, cost = part.total(fees), part.total(lambda block: fees(block) * block["sun"] / 100)
    return {"from": known[0] + ":00Z", "last_hour": known[-1] + ":00Z", "hours": len(known), "hours_without_price": sum(known[0] <= name <= known[-1] for name in names) - len(known),
            "burned_trx": number(burned), "rent_trx": number(cost), "sun_per_energy": number(part.ratio(lambda block: fees(block) * block["sun"], fees), 1)}


def figures(month, hours, saved, explorer, prices):
    """Every number of the report, from saved data only."""
    days = []
    for day in month_days(month):
        names = [hour_name(b.milliseconds(day) + n * HOUR) for n in range(25)]
        if not all(name in hours for name in names):
            break
        groups = [(hours[z] - hours[a], [saved[n] for n in picks(a, hours[a], hours[z]) if n in saved]) for a, z in zip(names, names[1:])]
        if any(len(blocks) != PER_HOUR for _, blocks in groups):
            break
        days.append((day.isoformat(), names[:-1], groups))
    if not days:
        raise SystemExit("no whole day in the state folder")
    names = [name for _, part, _ in days for name in part]
    sample = Sample([group for _, _, groups in days for group in groups])
    ok, burning = (lambda block: block["ok"]), (lambda block: len(good(block)))
    failed_fee = lambda block: sum(burn[3] for burn in block["burns"] if not burn[0]) / 1e6
    middle, middle_range = sample.median(lambda block: [burn[3] / 1e6 for burn in good(block)])
    first = dt.date.fromisoformat(month + "-01")
    before = (first - dt.timedelta(1)).strftime("%Y-%m")
    series = {row["day"]: row for row in explorer}
    now = [series[day] for day, _, _ in days]
    old = [series[day.isoformat()] for day in month_days(before)]
    per_day = lambda rows: sum(row["trx_burned"] for row in rows) / len(rows)
    month_sum, control = sum(row["trx_burned"] for row in now), sample.total(lambda block: block["fee_all"] / 1e6)
    report = {
        "month": month, "from": days[0][0], "to": days[-1][0], "days": len(days), "complete": len(days) == len(month_days(month)),
        "blocks": sum(size for size, _ in sample.groups), "blocks_read": sum(len(blocks) for _, blocks in sample.groups), "blocks_per_hour": PER_HOUR,
        "all_contracts": {"trx_burned": month_sum, "trx_burned_per_day": round(per_day(now)), "energy_burned": sum(row["energy_burned"] for row in now),
                          "burn_share_pct": round(100 * sum(row["energy_burned"] for row in now) / sum(row["energy_total"] for row in now), 1),
                          "sources": sorted({row["source"] for row in now}), "our_sample": number(control),
                          "month_before": {"month": before, "days": len(old), "trx_burned": sum(row["trx_burned"] for row in old), "trx_burned_per_day": round(per_day(old))},
                          "change_per_day_pct": round(100 * (per_day(now) / per_day(old) - 1), 1)},
        "usdt_transfers": {"count": number(sample.total(ok)), "burning": number(sample.total(burning)), "burning_pct": number(sample.ratio(burning, ok), 1, 100),
                           "trx_burned": number(sample.total(fees)), "part_of_all_burned_pct": number(sample.ratio(fees, lambda block: block["fee_all"] / 1e6), 1, 100),
                           "average_trx": number(sample.ratio(fees, burning), 2), "middle_trx": {"value": round(middle, 2), "range": [round(v, 2) for v in middle_range]},
                           "bandwidth_trx": number(sample.total(lambda block: block["net_ok"] / 1e6))},
        "failed_transfers": {"count": number(sample.total(lambda block: block["failed"])), "burning": number(sample.total(lambda block: len(block["burns"]) - burning(block))),
                             "trx_burned": number(sample.total(failed_fee))},
        "senders": {"burning_in_sample": len({burn[4] for _, blocks in sample.groups for block in blocks for burn in good(block)}),
                    "top_10_pct": top_share(sample, 10), "top_100_pct": top_share(sample, 100)},
        "rent": rented(sample, names, prices),
    }
    table = []
    for day, _, groups in days:
        part = Sample(groups)
        values = {"usdt_transfers": number(part.total(ok)), "burning_transfers": number(part.total(burning)), "usdt_trx_burned": number(part.total(fees)), "failed_trx_burned": number(part.total(failed_fee))}
        table.append({"day": day, "all_contracts_trx_burned": series[day]["trx_burned"], **{k: v for name, pair in values.items() for k, v in ((name, pair["value"]), (name + "_margin", pair["margin"]))}})
    blocks = [{"hour_utc": name + ":00Z", "blocks_in_hour": size, "block": block["n"], "usdt_transfers": block["ok"], "burning_transfers": burning(block), "usdt_trx_burned": round(fees(block), 6),
               "usdt_bandwidth_trx": round(block["net_ok"] / 1e6, 6), "failed_transfers": block["failed"], "failed_trx_burned": round(failed_fee(block), 6), "all_contracts_trx_burned": round(block["fee_all"] / 1e6, 6)}
              for name, (size, group) in zip(names, sample.groups) for block in group]
    return report, table, blocks


def check(state, draws=2000):
    """The estimate against hours that were read block by block: 2000 random draws of 10 blocks an hour, as in the report,
    and of 100, because few blocks make the 95% range a little too narrow. The report adds up more than 7000 blocks."""
    whole = {path.stem[5:]: list(lines(path).values()) for path in sorted(state.glob("hour-*.jsonl"))}
    measures = {"usdt_trx_burned": fees, "usdt_transfers": lambda block: block["ok"], "all_contracts_trx_burned": lambda block: block["fee_all"] / 1e6}
    dice, out = random.Random(1), {"draws": draws, "hours": {}, "measures": {}}
    for name, blocks in whole.items():
        numbers = sorted(block["n"] for block in blocks)
        if numbers != list(range(numbers[0], numbers[0] + len(numbers))) or {hour_name(block["t"]) for block in blocks} != {name}:
            raise SystemExit(f"{name} is not complete")
        out["hours"][name + ":00Z"] = {"blocks": len(blocks), **{key: round(sum(map(value, blocks))) for key, value in measures.items()}}
    for key, value in measures.items():
        truth = sum(value(block) for blocks in whole.values() for block in blocks)
        out["measures"][key] = {"truth": round(truth)}
        for count in (PER_HOUR, 100):
            found = [Sample([(len(blocks), dice.sample(blocks, count)) for blocks in whole.values()]).total(value) for _ in range(draws)]
            mean = sum(total for total, _ in found) / draws
            out["measures"][key][f"{count}_blocks_an_hour"] = {
                "mean_estimate": round(mean), "inside_95_pct": round(100 * sum(abs(total - truth) <= Z * error for total, error in found) / draws, 1),
                "real_spread": round(math.sqrt(sum((total - mean) ** 2 for total, _ in found) / draws)), "computed_spread": round(math.sqrt(sum(error * error for _, error in found) / draws))}
    return out


def write_csv(path, rows):
    with open(path, "w", newline="") as handle:
        out = csv.DictWriter(handle, list(rows[0]), lineterminator="\n")
        out.writeheader()
        out.writerows(rows)


PRICES = "https://raw.githubusercontent.com/Tronergy/tron-energy-price-history/main/prices-hourly.csv"
NEWER = "https://apiv2.tronergy.io/api/relayer_tron/public/price-history?hours=168&energy=65000"


def read_prices(state):
    """Our public price of each hour, in sun for one energy. Hours without a quote of their own are left out."""
    call = urllib.request.Request(PRICES, headers={"User-Agent": "tron-burn-share/1.0"})
    with urllib.request.urlopen(call, timeout=40, context=b.TLS) as answer:
        rows = list(csv.DictReader(answer.read().decode().splitlines()))
    prices = {row["hour_utc"][:13]: float(row["sun_per_energy"]) for row in rows if row["basis"] == "quote"}
    known = {row["hour_utc"][:13] for row in rows}
    for point in b.request(NEWER)["points"]:
        if point["basis"] == "quote" and point["time"][:13] not in known:
            prices[point["time"][:13]] = point["sunPerEnergy"]
    (state / "prices.json").write_text(json.dumps(dict(sorted(prices.items())), indent=0))


def read_explorer(month, state, until=None):
    first = (dt.date.fromisoformat(month + "-01") - dt.timedelta(1)).replace(day=1)
    last = min(month_days(month)[-1], until or dt.date.max, dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(1))
    rows = b.from_explorer(first, last)
    if b.missing_days([{"day": d.isoformat()} for d in (b.FIRST + dt.timedelta(n) for n in range((first - b.FIRST).days))] + rows, last):
        raise SystemExit("TronScan has no number yet for the last day. Try again after 03:00 UTC.")
    (state / "explorer.json").write_text(json.dumps(rows, indent=0))


LINES = {
    "en": "**{from} to {to}:** plain USDT transfers burned about **{burned:,} TRX** for energy (95% margin ±{margin:,}). That is {part}% of all TRX burned for contract energy ({all:,} TRX). {burning:,} of {count:,} transfers burned ({pct}%), {average} TRX on average, middle value {middle} TRX. Failed transfers burned {failed:,} TRX more (±{failed_margin:,}).",
    "ru": "**С {from} по {to}:** обычные переводы USDT сожгли за энергию около **{burned:,} TRX** (погрешность ±{margin:,}, 95%). Это {part}% всех TRX, сожжённых за энергию контрактов ({all:,} TRX). TRX сжигали {burning:,} переводов из {count:,} ({pct}%), в среднем {average} TRX, медиана {middle} TRX. Неудачные переводы сожгли ещё {failed:,} TRX (±{failed_margin:,}).",
    "zh": "**{from} 至 {to}：** 普通 USDT 转账为能量燃烧了约 **{burned:,} TRX**（95% 误差 ±{margin:,}），占全部合约能量燃烧量（{all:,} TRX）的 {part}%。{count:,} 笔转账中有 {burning:,} 笔燃烧了 TRX（{pct}%），平均 {average} TRX，中位数 {middle} TRX。失败的转账另外燃烧了 {failed:,} TRX（±{failed_margin:,}）。",
}


def readme(text, report):
    usdt, failed = report["usdt_transfers"], report["failed_transfers"]
    thousand = lambda value: round(value, -3)
    values = {"from": report["from"], "to": report["to"], "burned": thousand(usdt["trx_burned"]["value"]), "margin": thousand(usdt["trx_burned"]["margin"]), "part": usdt["part_of_all_burned_pct"]["value"],
              "all": thousand(report["all_contracts"]["trx_burned"]), "burning": thousand(usdt["burning"]["value"]), "count": thousand(usdt["count"]["value"]), "pct": usdt["burning_pct"]["value"],
              "average": usdt["average_trx"]["value"], "middle": usdt["middle_trx"]["value"], "failed": thousand(failed["trx_burned"]["value"]), "failed_margin": thousand(failed["trx_burned"]["margin"])}
    for lang, line in LINES.items():
        text, count = b.re.subn(rf"(<!-- month:{lang} -->\n).*?(\n<!-- end month -->)", lambda m: m[1] + line.format(**values) + m[2], text, flags=b.re.S)
        if count != 1:
            raise ValueError(f"README.md needs one place for the month in {lang}")
    return text


def build(month, state, root=b.ROOT):
    get = lambda name: json.loads((state / name).read_text())
    report, table, blocks = figures(month, get("hours.json"), lines(state / "blocks.jsonl"), get("explorer.json"), get("prices.json"))
    if (state / "rise.json").exists():
        report["rise"] = get("rise.json")
    folder = root / "data" / month
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "report.json").write_text(json.dumps(report, indent=1) + "\n")
    write_csv(folder / "days.csv", table)
    write_csv(folder / "blocks.csv", blocks)
    page = root / "README.md"
    page.write_text(readme(page.read_text(), report))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["read", "build", "hour", "check"])
    parser.add_argument("period", help="a month, 2026-12, or an hour, 2026-12-10T14")
    parser.add_argument("--state", type=pathlib.Path, required=True)
    parser.add_argument("--until", type=dt.date.fromisoformat, help="read only to this day")
    options = parser.parse_args()
    if options.command == "hour":
        read_hour(options.period, options.state)
    elif options.command == "check":
        found = json.dumps(check(options.state), indent=1)
        (b.ROOT / "data" / options.period / "check.json").write_text(found + "\n")
        print(found)
    elif options.command == "read":
        read_explorer(options.period, options.state, options.until)
        read_prices(options.state)
        read(options.period, options.state, options.until)
    else:
        print(json.dumps(build(options.period, options.state), indent=1))


if __name__ == "__main__":
    main()
