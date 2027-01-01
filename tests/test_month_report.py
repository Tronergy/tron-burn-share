import csv, json, pathlib, random, sys, tempfile, unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import month_report as m

FOLDER = ROOT / "data/2026-12"


def tx(name, receipt, contract=m.USDT, data=m.TRANSFER + "0" * 128, owner="41aa"):
    return {"txID": name, "raw_data": {"contract": [{"parameter": {"value": {"contract_address": contract, "data": data, "owner_address": owner}}}]}}, receipt


def block(burned, ok=None):
    return {"ok": ok if ok is not None else len(burned), "failed": 0, "burns": [[1, 64285, 0, round(fee * 1e6), sender] for fee, sender in burned]}


class Blocks(unittest.TestCase):
    def test_only_direct_transfers_count_and_the_fee_is_the_one_of_the_receipt(self):
        pairs = [tx("a", {"result": "SUCCESS", "energy_usage_total": 64285, "energy_fee": 6428500, "net_fee": 345000}),
                 tx("b", {"result": "SUCCESS", "energy_usage_total": 64285, "energy_usage": 64285}),
                 tx("c", {"result": "OUT_OF_ENERGY", "energy_usage_total": 30000, "energy_fee": 3000000}),
                 tx("d", {"result": "SUCCESS", "energy_usage_total": 90000, "energy_fee": 9000000}, data="23b872dd"),
                 tx("e", {"result": "SUCCESS", "energy_usage_total": 50000, "energy_fee": 5000000}, contract="41bb")]
        got = m.count_block(1, 2, [t for t, _ in pairs], {t["txID"]: r for t, r in pairs})
        self.assertEqual((got["ok"], got["failed"], got["net_ok"], got["fee_all"]), (2, 1, 345000, 23428500))
        self.assertEqual([burn[:4] for burn in got["burns"]], [[1, 64285, 0, 6428500], [0, 30000, 0, 3000000]])
        self.assertNotIn("41aa", json.dumps(got))
        self.assertEqual(m.fees(got), 6.4285)

    def test_a_node_without_receipts_never_makes_an_empty_block(self):
        body = {"block_header": {"raw_data": {"number": 5, "timestamp": 1}}, "transactions": [tx("a", {})[0]]}
        with mock.patch.object(m, "ask", side_effect=lambda node, path, body_: body if path == "getblockbynum" else []):
            with self.assertRaisesRegex(ValueError, "0 receipts for 1"):
                m.read_block(5)

    def test_another_block_is_refused(self):
        with mock.patch.object(m, "ask", return_value={"block_header": {"raw_data": {"number": 9, "timestamp": 1}}}):
            with self.assertRaisesRegex(ValueError, "asked for block 5, got 9"):
                m.read_block(5)

    def test_ten_different_blocks_of_the_hour_and_the_same_ones_next_time(self):
        got = m.picks("2026-12-01T00", 100, 1300)
        self.assertEqual(got, m.picks("2026-12-01T00", 100, 1300))
        self.assertNotEqual(got, m.picks("2026-12-01T01", 100, 1300))
        self.assertEqual(len(set(got)), m.PER_HOUR)
        self.assertTrue(all(100 <= n < 1300 for n in got))

    def test_the_first_block_of_an_hour_also_after_missing_blocks(self):
        times = [n * 3000 for n in range(100)] + [n * 3000 for n in range(104, 2000)]
        for guess in (1, 90, 700, 1800):
            with mock.patch.object(m, "block_time", side_effect=lambda n: times[n]):
                self.assertEqual(times[m.first_at(306_000, guess)], 312_000)


class Estimates(unittest.TestCase):
    def test_a_whole_hour_has_no_error_and_a_sample_the_textbook_one(self):
        blocks = [block([(2, "a")]), block([(4, "a")]), block([(9, "b")])]
        self.assertEqual(m.Sample([(3, blocks)]).total(m.fees), (15, 0))
        total, error = m.Sample([(30, blocks)]).total(m.fees)
        self.assertAlmostEqual(total, 150)
        self.assertAlmostEqual(error, (30 * 27 * 13 / 3) ** 0.5)

    def test_the_range_holds_the_truth_in_about_95_of_100_draws(self):
        dice = random.Random(3)
        hours = [[block([(dice.choice((6.4285, 13.0285)), str(dice.random())) for _ in range(int(dice.expovariate(1 / (5 + n % 9))))], 80) for _ in range(300)] for n in range(24)]
        truth = sum(m.fees(b) for hour in hours for b in hour)
        middles = sorted(burn[3] / 1e6 for hour in hours for b in hour for burn in b["burns"])
        inside = ratio_inside = 0
        for _ in range(400):
            sample = m.Sample([(300, dice.sample(hour, 10)) for hour in hours])
            total, error = sample.total(m.fees)
            inside += abs(total - truth) <= m.Z * error
            share, error = sample.ratio(m.fees, lambda b: b["ok"])
            ratio_inside += abs(share - truth / (80 * 7200)) <= m.Z * error
            self.assertIn(sample.median(lambda b: [burn[3] / 1e6 for burn in b["burns"]])[0], (6.4285, 13.0285))
        self.assertTrue(365 <= inside <= 394, inside)
        self.assertTrue(365 <= ratio_inside <= 394, ratio_inside)
        self.assertIn(m.Sample([(300, hour) for hour in hours]).median(lambda b: [burn[3] / 1e6 for burn in b["burns"]])[0], (middles[len(middles) // 2], middles[(len(middles) - 1) // 2]))

    def test_share_of_the_largest_senders(self):
        blocks = [block([(60, "big"), (10, str(n))]) for n in range(20)]
        got = m.top_share(m.Sample([(20, blocks)]), 1)
        self.assertEqual((got["value"], got["margin"], got["other_half"]), (85.7, 0, 85.7))

    def test_rent_uses_the_price_of_each_hour_and_only_known_hours(self):
        sample = m.Sample([(2, [block([(10, "a")])] * 2), (2, [block([(20, "a")])] * 2), (2, [block([(99, "a")])] * 2)])
        got = m.rented(sample, ["h1", "h2", "h3"], {"h1": 20, "h2": 30})
        self.assertEqual((got["burned_trx"]["value"], got["rent_trx"]["value"], got["hours"]), (60, 16, 2))


class Published(unittest.TestCase):
    def setUp(self):
        self.report = json.loads((FOLDER / "report.json").read_text())
        read = lambda name: list(csv.DictReader((FOLDER / name).read_text().splitlines()))
        self.days, self.blocks = read("days.csv"), read("blocks.csv")

    def test_the_sums_can_be_computed_again_from_the_public_blocks(self):
        hours = {}
        for row in self.blocks:
            hours.setdefault(row["hour_utc"], []).append(row)
        self.assertEqual(len(hours), 24 * self.report["days"])
        sample = m.Sample([(int(rows[0]["blocks_in_hour"]), rows) for rows in hours.values()])
        self.assertEqual({len(rows) for rows in hours.values()}, {m.PER_HOUR})
        usdt, failed = self.report["usdt_transfers"], self.report["failed_transfers"]
        for column, want in (("usdt_transfers", usdt["count"]), ("burning_transfers", usdt["burning"]), ("usdt_trx_burned", usdt["trx_burned"]), ("usdt_bandwidth_trx", usdt["bandwidth_trx"]),
                             ("failed_transfers", failed["count"]), ("failed_trx_burned", failed["trx_burned"]), ("all_contracts_trx_burned", self.report["all_contracts"]["our_sample"])):
            got = m.number(sample.total(lambda row: float(row[column])))
            self.assertAlmostEqual(got["value"], want["value"], delta=2, msg=column)
            self.assertAlmostEqual(got["margin"], want["margin"], delta=2, msg=column)

    def test_the_days_add_up_to_the_month(self):
        self.assertEqual(len(self.days), self.report["days"])
        self.assertEqual(sum(int(row["all_contracts_trx_burned"]) for row in self.days), self.report["all_contracts"]["trx_burned"])
        for column, want in (("usdt_transfers", "count"), ("usdt_trx_burned", "trx_burned")):
            self.assertAlmostEqual(sum(int(row[column]) for row in self.days), self.report["usdt_transfers"][want]["value"], delta=40)

    def test_our_sample_agrees_with_the_explorer(self):
        whole = self.report["all_contracts"]
        self.assertLess(abs(whole["our_sample"]["value"] - whole["trx_burned"]), 2 * whole["our_sample"]["margin"])

    def test_readme_says_the_numbers_of_the_report(self):
        text = (ROOT / "README.md").read_text()
        self.assertEqual(m.readme(text, self.report), text)

    def test_the_rise_adds_up_and_the_readme_says_it(self):
        rise, text = self.report["rise"], (ROOT / "README.md").read_text()
        for part in (rise["one_wallet_program"], rise["whole_chain"]):
            self.assertAlmostEqual(part["rise"]["value"], part["after"]["value"] - part["before"]["value"], delta=2)
            self.assertIn(f"{round(part['rise']['value'], -3):,}", text)
            self.assertIn(f"±{round(part['rise']['margin'], -3):,}", text)
        self.assertIn(f"{round(rise['payments_to_the_service']['before']['value'], -3):,}", text)
        self.assertEqual(rise["payments_to_the_service"]["after"]["value"], 0)

    def test_the_check_with_whole_hours_held(self):
        check = json.loads((FOLDER / "check.json").read_text())
        self.assertEqual(len(check["hours"]), 2)
        for name, found in check["measures"].items():
            for part in ("10_blocks_an_hour", "100_blocks_an_hour"):
                self.assertAlmostEqual(found[part]["mean_estimate"] / found["truth"], 1, delta=0.02, msg=name)
                self.assertAlmostEqual(found[part]["computed_spread"] / found[part]["real_spread"], 1, delta=0.1, msg=name)
            self.assertAlmostEqual(found["100_blocks_an_hour"]["inside_95_pct"], 95, delta=2, msg=name)


if __name__ == "__main__":
    unittest.main()
