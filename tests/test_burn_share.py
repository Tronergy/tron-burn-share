import csv, datetime as dt, json, pathlib, re, shutil, sys, tempfile, unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import burn_share as b
import transfer_study

# The address of the stopped fee service, named in wallet-fee-2026-12-24/README.md. No sender is ever named.
SERVICE = {"4129228e5d382b7a2c2a0dbc05e6d6507f4dbb3bbe", "TDii6vao7xyWg2rKPbCPWVRpSmne8xcqYx"}


def day(name, share, source="tronscan"):
    return b.row(name, 1000, share * 10, source)


class Rows(unittest.TestCase):
    def test_price_of_the_network_changes_with_the_cut(self):
        self.assertEqual(b.row("2025-08-29", 2e11, 3e10, "x")["trx_burned"], 6_300_000)
        self.assertEqual(b.row("2025-08-30", 2e11, 3e10, "x")["trx_burned"], 3_000_000)

    def test_impossible_numbers_stop_the_run(self):
        for total, burned in ((100, 101), (100, 0), (0, 0)):
            with self.assertRaises(ValueError):
                b.row("2026-01-01", total, burned, "x")

    def test_explorer_replaces_a_sample_and_not_the_other_way(self):
        sample, real = day("2026-01-02", 12, "sample of 400 blocks"), day("2026-01-02", 11)
        self.assertEqual(b.merge([sample], [real]), [real])
        self.assertEqual(b.merge([real], [sample]), [real])

    def test_explorer_correction_wins(self):
        self.assertEqual(b.merge([day("2026-01-02", 11)], [day("2026-01-02", 10)])[0]["burn_share_pct"], 10)

    def test_unfinished_day_of_the_explorer_is_left_out(self):
        answer = {"data": [{"day": "2026-01-01", "total_energy": 100, "trx": 9}, {"day": "2026-01-02", "total_energy": 5, "trx": 1}]}
        with mock.patch.object(b, "request", return_value=answer), mock.patch.object(b.time, "sleep"):
            self.assertEqual([r["day"] for r in b.from_explorer(dt.date(2026, 1, 1), dt.date(2026, 1, 1))], ["2026-01-01"])

    def test_summary_names_the_last_day_as_high(self):
        rows = [day("2026-01-01", 20), day("2026-01-02", 9), day("2026-01-03", 15)]
        self.assertEqual(b.summary(rows)["last_day_as_high"], "2026-01-01")


class Chain(unittest.TestCase):
    def test_sample_scales_and_shares(self):
        def answer(url, body=None, tries=4):
            start = b.milliseconds(dt.date(2026, 1, 1)) - 3000 * 1000
            if url.endswith("getnowblock"):
                return {"block_header": {"raw_data": {"number": 60000, "timestamp": start + 60000 * 3000}}}
            if url.endswith("getblockbynum"):
                return {"block_header": {"raw_data": {"number": body["num"], "timestamp": start + body["num"] * 3000}}, "transactions": [{"txID": name} for name in "abc"]}
            fees = {"a": {"energy_usage_total": 65000, "energy_fee": 1_300_000}, "b": {"energy_usage_total": 65000}, "c": {}}
            return [{"id": name, "blockNumber": body["num"], "receipt": receipt} for name, receipt in fees.items()]
        with mock.patch.object(b, "request", side_effect=answer):
            got = b.from_chain(dt.date(2026, 1, 1), blocks=50)
        self.assertEqual(got["burn_share_pct"], 10.0)
        self.assertEqual(got["energy_total"], 28800 * 130000)
        self.assertEqual(got["source"], "sample of 50 blocks")

    def test_another_block_or_no_block_is_never_taken_for_the_one_asked(self):
        block = lambda number: {"block_header": {"raw_data": {"number": number, "timestamp": 1}}}
        with mock.patch.object(b.time, "sleep"):
            with mock.patch.object(b, "request", side_effect=[{}, block(9), block(5)]) as asked:
                self.assertEqual(b.read_block(5), block(5))
                self.assertEqual(asked.call_count, 3)
            for wrong in ({}, block(9), {"Error": "busy"}):
                with mock.patch.object(b, "request", return_value=wrong), self.assertRaisesRegex(ValueError, "does not have block 5"):
                    b.read_block(5)

    def test_missing_receipts_are_no_block_without_fees(self):
        block = {"transactions": [{"txID": "a"}]}
        good = [{"id": "a", "blockNumber": 5}]
        with mock.patch.object(b.time, "sleep"):
            with mock.patch.object(b, "request", side_effect=[[], good]):
                self.assertEqual(b.receipts(5, block), good)
            for wrong in ([], {}, [{"id": "b", "blockNumber": 5}], [{"id": "a", "blockNumber": 9}]):
                with mock.patch.object(b, "request", return_value=wrong), self.assertRaisesRegex(ValueError, "receipts of block 5"):
                    b.receipts(5, block)
            with mock.patch.object(b, "request", return_value=[]):
                self.assertEqual(b.receipts(5, {}), [])

    def test_a_day_at_the_old_price_is_refused(self):
        with self.assertRaises(ValueError):
            b.from_chain(dt.date(2025, 8, 29))


class Transfers(unittest.TestCase):
    def test_full_fee_needs_a_burn_and_no_own_energy(self):
        rows = [("a", 5, 64285, 0, 6_428_500), ("b", 50, 130285, 0, 13_028_500), ("c", 50, 64285, 30000, 3_428_500), ("d", 50, 64285, 64285, 0)]
        got = transfer_study.totals([rows, []], 28800)
        self.assertEqual((got["full_fee_pct"], got["senders_burning_in_sample"]), (50.0, 3))
        self.assertEqual((got["transfers_per_day"], got["full_fee_per_day"]), (58000, 29000))
        self.assertEqual((got["under_10_usdt_per_day"], got["full_fee_to_address_without_usdt_per_day"]), (14000, 14000))


class Update(unittest.TestCase):
    def test_silent_explorer_gives_a_marked_sample_and_keeps_the_rest(self):
        rows = [day("2026-01-01", 9)]
        sample = day("2026-01-02", 12, "sample of 400 blocks")
        with mock.patch.object(b, "load", return_value=rows), mock.patch.object(b, "from_explorer", side_effect=OSError("401")), \
             mock.patch.object(b, "missing_days", side_effect=[[dt.date(2026, 1, 2)], []]), \
             mock.patch.object(b, "from_chain", return_value=sample), mock.patch.object(b, "write", side_effect=lambda r: r):
            self.assertEqual(b.update(400, dt.date(2026, 1, 3)), rows + [sample])


class Files(unittest.TestCase):
    def test_published_files_agree_and_have_every_day(self):
        rows = b.load()
        data = json.loads((ROOT / "data/daily.json").read_text())
        self.assertEqual(data["days"], rows)
        self.assertEqual(data["summary"], b.summary(rows))
        self.assertEqual(b.missing_days(rows, dt.date.fromisoformat(rows[-1]["day"])), [])
        for r in rows:
            self.assertAlmostEqual(r["burn_share_pct"], 100 * r["energy_burned"] / r["energy_total"], delta=0.006)

    def test_render_changes_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            shutil.copy(ROOT / "README.md", root)
            b.write(b.load(), root)
            for name in ("README.md", "chart.svg", "data/daily.csv", "data/daily.json"):
                self.assertEqual((root / name).read_text(), (ROOT / name).read_text(), name)

    def test_no_wallet_address_anywhere(self):
        for path in [p for p in ROOT.rglob("*") if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts]:
            found = re.findall(r"\bT[1-9A-HJ-NP-Za-km-z]{33}\b|\b41[0-9a-f]{40}\b", path.read_text())
            allowed = {transfer_study.USDT} | (SERVICE if path.parent.name == "wallet-fee-2026-12-24" or path == pathlib.Path(__file__).resolve() else set())
            self.assertLessEqual(set(found), allowed, path)


if __name__ == "__main__":
    unittest.main()
