#!/usr/bin/env python3
"""How much of the energy used on TRON is paid by burning TRX, one line for each UTC day.

  python3 burn_share.py update   read new days, write data/daily.csv, data/daily.json, chart.svg and the README figures
  python3 burn_share.py render   write the same files again from data/daily.csv, without network
  python3 burn_share.py sample 2026-12-29 --blocks 400   measure one day from random blocks and print it

Python standard library only, no key.
"""
import argparse, concurrent.futures, csv, datetime as dt, json, os, pathlib, random, re, ssl, sys, time, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent
SCAN = "https://apilist.tronscanapi.com/api/energystatistic?start_timestamp={}&end_timestamp={}"
NODE = os.environ.get("TRON_NODE", "https://tron-rpc.publicnode.com")
FIRST = dt.date(2025, 1, 1)
CUT = "2025-08-30"  # First full day at 100 sun for one unit of energy. Before it was 210.
FIELDS = ["day", "burn_share_pct", "energy_total", "energy_burned", "trx_burned", "source"]
AGAIN = 10  # Days that are read again, because the explorer can correct them.
CA = "/etc/ssl/cert.pem"
TLS = ssl.create_default_context(cafile=CA if os.path.exists(CA) else None)


def request(url, body=None, tries=4):
    for attempt in range(tries):
        try:
            data = None if body is None else json.dumps(body).encode()
            call = urllib.request.Request(url, data, {"Content-Type": "application/json", "User-Agent": "tron-burn-share/1.0"})
            with urllib.request.urlopen(call, timeout=40, context=TLS) as answer:
                return json.load(answer)
        except (OSError, ValueError) as error:
            last = error
            time.sleep(2 ** attempt)
    raise last


def milliseconds(day):
    return int(dt.datetime.combine(day, dt.time(), dt.timezone.utc).timestamp() * 1000)


def row(day, total, burned, source):
    if not 0 < burned <= total:
        raise ValueError(f"{day}: burned {burned} of {total} is not possible")
    sun = 100 if day >= CUT else 210
    return {"day": day, "burn_share_pct": round(100 * burned / total, 2), "energy_total": int(total), "energy_burned": int(burned),
            "trx_burned": round(burned * sun / 1e6), "source": source}


def from_explorer(first, last):
    """The daily energy split of TronScan. Only finished days."""
    rows, cursor = [], first
    while cursor <= last:
        end = min(cursor + dt.timedelta(days=30), last + dt.timedelta(days=1))
        for item in request(SCAN.format(milliseconds(cursor), milliseconds(end)))["data"]:
            if first.isoformat() <= item["day"] <= last.isoformat():
                rows.append(row(item["day"], item["total_energy"], item["trx"], "tronscan"))
        cursor = end if end > cursor else last + dt.timedelta(days=1)
        if end > last:
            break
        time.sleep(1)
    return rows


def read_block(number, tries=6):
    """The block with this number. The machines behind a public node keep different numbers of days: for an older block one
    answers with nothing, or with another block. Then the next one is asked, and after the last try this stops."""
    for attempt in range(tries):
        block = request(NODE + "/wallet/getblockbynum", {"num": number})
        head = block.get("block_header", {}).get("raw_data", {})
        if head.get("number") == number and "timestamp" in head:
            return block
        time.sleep(attempt)
    raise ValueError(f"the node does not have block {number}")


def receipts(number, block, tries=6):
    """The receipts of all transactions of this block, and of no other."""
    wanted = {tx["txID"] for tx in block.get("transactions", [])}
    for attempt in range(tries):
        infos = request(NODE + "/wallet/gettransactioninfobyblocknum", {"num": number})
        if isinstance(infos, list) and {info.get("id") for info in infos} == wanted and all(info.get("blockNumber") == number for info in infos):
            return infos
        time.sleep(attempt)
    raise ValueError(f"the node does not have the receipts of block {number}")


def block_time(number):
    return read_block(number)["block_header"]["raw_data"]["timestamp"]


def first_block(moment, head):
    low = max(1, head["number"] - (head["timestamp"] - moment) // 3000 - 200)
    high = head["number"]
    while low < high:
        middle = (low + high) // 2
        if block_time(middle) < moment:
            low = middle + 1
        else:
            high = middle
    return low


def block_energy(number):
    total = burned = 0
    for info in receipts(number, read_block(number)):
        receipt = info.get("receipt", {})
        total += receipt.get("energy_usage_total", 0)
        burned += receipt.get("energy_fee", 0)
    return total, burned / 100


def from_chain(day, blocks=400, seed=7):
    """One day estimated from random blocks. For days that the explorer has not published."""
    if day.isoformat() < CUT:
        raise ValueError("the sample counts 100 sun for one unit of energy, so it starts on " + CUT)
    head = request(NODE + "/wallet/getnowblock", {})["block_header"]["raw_data"]
    head = {"number": head["number"] - 40, "timestamp": head["timestamp"] - 120_000}
    start = milliseconds(day)
    if start + 86_400_000 > head["timestamp"]:
        raise ValueError(f"{day} is not finished")
    first, last = first_block(start, head), first_block(start + 86_400_000, head)
    step, dice = (last - first) / blocks, random.Random(seed)
    picks = [first + int(step * n + dice.random() * step) for n in range(blocks)]
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        read = list(pool.map(block_energy, picks))
    scale = (last - first) / blocks
    return row(day.isoformat(), sum(r[0] for r in read) * scale, sum(r[1] for r in read) * scale, f"sample of {blocks} blocks")


def merge(old, new):
    """New rows win, but a sample never replaces a number of the explorer."""
    days = {r["day"]: r for r in old}
    for r in new:
        if r["source"] == "tronscan" or days.get(r["day"], {}).get("source") != "tronscan":
            days[r["day"]] = r
    return [days[d] for d in sorted(days)]


def load(path=None):
    path = path or ROOT / "data/daily.csv"
    if not path.exists():
        return []
    with open(path, newline="") as handle:
        return [{**r, "burn_share_pct": float(r["burn_share_pct"]), **{k: int(r[k]) for k in FIELDS[2:5]}} for r in csv.DictReader(handle)]


def missing_days(rows, last):
    have = {r["day"] for r in rows}
    return [d for d in ((FIRST + dt.timedelta(n)) for n in range((last - FIRST).days + 1)) if d.isoformat() not in have]


def summary(rows):
    last = rows[-1]
    week, before = rows[-7:], rows[-14:-7]
    share = lambda part: round(100 * sum(r["energy_burned"] for r in part) / sum(r["energy_total"] for r in part), 1)
    higher = [r["day"] for r in rows[:-1] if r["burn_share_pct"] >= last["burn_share_pct"]]
    return {"last_day": last["day"], "share": last["burn_share_pct"], "trx_burned": last["trx_burned"], "source": last["source"],
            "week_share": share(week), "week_before_share": share(before) if before else None, "last_day_as_high": higher[-1] if higher else None}


def chart(rows, days=180):
    """A line of the last days as SVG, 880 by 320."""
    part = rows[-days:]
    left, right, top, bottom = 48, 864, 24, 280
    high = max(5, (int(max(r["burn_share_pct"] for r in part)) // 5 + 1) * 5)
    x = lambda n: round(left + (right - left) * n / max(1, len(part) - 1), 1)
    y = lambda v: round(bottom - (bottom - top) * v / high, 1)
    out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 320" role="img" font-family="monospace" font-size="11">',
           f'<title>Share of TRON energy paid by burning TRX, {part[0]["day"]} to {part[-1]["day"]}</title>', '<rect width="880" height="320" fill="#fff"/>']
    for v in range(0, high + 1, 5):
        out.append(f'<line x1="{left}" x2="{right}" y1="{y(v)}" y2="{y(v)}" stroke="#ddd"/><text x="{left - 8}" y="{y(v) + 4}" text-anchor="end" fill="#555">{v}%</text>')
    for n, r in enumerate(part):
        if r["day"].endswith("-01"):
            out.append(f'<line x1="{x(n)}" x2="{x(n)}" y1="{bottom}" y2="{bottom + 6}" stroke="#111"/><text x="{x(n)}" y="{bottom + 22}" text-anchor="middle" fill="#555">{r["day"][:7]}</text>')
    out.append('<path fill="none" stroke="#1f4fff" stroke-width="2" d="M' + "L".join(f'{x(n)} {y(r["burn_share_pct"])}' for n, r in enumerate(part)) + '"/>')
    end = part[-1]
    out.append(f'<circle cx="{x(len(part) - 1)}" cy="{y(end["burn_share_pct"])}" r="4" fill="#ff5a1f"/>')
    out.append(f'<text x="{right}" y="{max(14, y(end["burn_share_pct"]) - 10)}" text-anchor="end" font-weight="bold" fill="#111">{end["burn_share_pct"]:.1f}% on {end["day"]}</text>')
    out.append(f'<text x="{left}" y="314" fill="#555">Tronergy, tron-burn-share. Data from TronScan. Free to use with credit</text></svg>')
    return "\n".join(out) + "\n"


TEXT = {
    "en": "On **{last_day}** burning paid for **{share}%** of all energy used on TRON, about {trx:,} TRX.{sampled} Last 7 days: {week_share}%. The 7 days before: {week_before_share}%.",
    "ru": "**{last_day}** сжигание TRX оплатило **{share}%** всей энергии в сети TRON, около {trx:,} TRX.{sampled} За последние 7 дней: {week_share}%. За 7 дней до них: {week_before_share}%.",
    "zh": "**{last_day}**，TRON 网络消耗的能量中有 **{share}%** 通过燃烧 TRX 支付，约 {trx:,} TRX。{sampled}最近 7 天：{week_share}%。再往前 7 天：{week_before_share}%。",
}
SAMPLED = {"en": " This day is estimated from random blocks.", "ru": " Этот день оценён по случайным блокам.", "zh": "这一天按随机抽取的区块估算。"}


def readme(text, facts):
    for lang, line in TEXT.items():
        sampled = "" if facts["source"] == "tronscan" else SAMPLED[lang]
        value = line.format(**{**facts, "trx": facts["trx_burned"], "sampled": sampled})
        text, count = re.subn(rf"(<!-- today:{lang} -->\n).*?(\n<!-- end -->)", lambda m: m[1] + value + m[2], text, flags=re.S)
        if count != 1:
            raise ValueError(f"README.md needs one place for {lang}")
    return text


def write(rows, root=ROOT):
    (root / "data").mkdir(exist_ok=True)
    with open(root / "data/daily.csv", "w", newline="") as handle:
        out = csv.DictWriter(handle, FIELDS, lineterminator="\n")
        out.writeheader()
        out.writerows(rows)
    facts = summary(rows)
    lines = ",\n".join("  " + json.dumps(r) for r in rows)
    head = json.dumps({"name": "tron-burn-share", "licence": "CC BY 4.0, credit Tronergy and TronScan", "summary": facts})[:-1]
    (root / "data/daily.json").write_text(head + ', "days": [\n' + lines + "\n]}\n")
    (root / "chart.svg").write_text(chart(rows))
    page = root / "README.md"
    if page.exists():
        page.write_text(readme(page.read_text(), facts))
    return facts


def update(blocks, today=None):
    rows = load()
    last = (today or dt.datetime.now(dt.timezone.utc).date()) - dt.timedelta(days=1)
    start = max(FIRST, dt.date.fromisoformat(rows[-1]["day"]) - dt.timedelta(days=AGAIN)) if rows else FIRST
    try:
        rows = merge(rows, from_explorer(start, last))
    except Exception as error:
        print(f"TronScan did not answer: {error}", file=sys.stderr)
    for day in missing_days(rows, last)[-3:]:
        rows = merge(rows, [from_chain(day, blocks)])
    gaps = missing_days(rows, last)
    if gaps:
        print("days without a number:", ", ".join(d.isoformat() for d in gaps), file=sys.stderr)
    return write(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["update", "render", "sample"])
    parser.add_argument("day", nargs="?", type=dt.date.fromisoformat)
    parser.add_argument("--blocks", type=int, default=400)
    options = parser.parse_args()
    if options.command == "sample":
        if not options.day:
            parser.error("sample needs a day")
        print(json.dumps(from_chain(options.day, options.blocks)))
    else:
        print(json.dumps(update(options.blocks) if options.command == "update" else write(load())))


if __name__ == "__main__":
    main()
