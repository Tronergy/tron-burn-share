# A fee service on TRON stopped on 24 December 2026: 137,000 USDT transfers a day burn TRX

One large group of USDT transfers on TRON looks as if a single wallet program signs them. Until 24 December 2026, 15:58 UTC, almost all of them had energy and burned nothing. One minute later most of them burned TRX, and on 31 December they still did.

| | Before (15 to 24 December, 14:59 UTC) | After (24 December, 17:00 UTC, to 31 December, 08:38 UTC) |
| --- | ---: | ---: |
| Transfers of the group in the sample | 8,129 | 4,901 |
| Burned the full energy fee | 171 (2.1%) | 4,287 (87.5%) |
| Burned nothing for energy | 7,910 (97.3%) | 588 (12.0%) |
| Payments to the service address, same blocks | 7,805 | 16 |

- **Minute of the change.** All 400 blocks from 15:50 to 16:09 UTC were read. 15:58: 0 of 140 transfers burned the full fee, 131 payments to the service. 15:59: 66 of 109, 23 payments. 16:02: 84 of 105, no payment. A few payments still came until 19:53 UTC.
- **Size.** On 30 December 137,000 transfers (±11,000) burned the full fee, 1.25 million TRX (±0.10 million) in all.
- **A shorter disturbance** came first: on 19 December from about 14:00 UTC to the end of the day, 71 of 258 transfers of the group burned the full fee.
- **Still so on 31 December.** 120 more random blocks from 08:03 to 10:01 UTC: 581 of 676 burned the full fee.

## What the users paid before

A user sent a small payment to TDii6vao7xyWg2rKPbCPWVRpSmne8xcqYx, and energy for one transfer came. The usual payment was 5.7168 TRX (recipient holds USDT) or 10.4368 TRX (recipient holds none), or in USDT 3.22 and 4.71 (middle values of 960 and 823 payments that stand in the same block as the transfer). Burning costs 6.4285 and 13.0285 TRX. So the payment in TRX was a little lower than the burn. The payment in USDT was higher than the burn at the TRX price of 23 December (0.283 dollars), but it needed no TRX.

## How the group is defined

A `transfer` call of the USDT contract with both marks:

1. `expiration` minus `timestamp` is exactly 36,000,000 ms, 10 hours. This is the default of an open source signing library that several wallets can use.
2. `fee_limit` is exactly 6,446,000 or 13,046,000 sun, the burn price of the transfer plus 0.0175 TRX.

"Full fee" means `energy_fee` of 6 TRX or more in the receipt. "Burned nothing" means `energy_fee` 0.

## What we do not know

- The name of the wallet. We have not tested an app, so we do not name one. If you know, please open an issue.
- Who stopped the service, why, and if it will come back. We found no public notice in English, Russian, Chinese, Spanish, Portuguese, Turkish or Vietnamese on 31 December.
- If another program with the same two marks is in the group.
- How many people this is. A day counts transfers.

## Files

| File | Content |
| --- | --- |
| `hourly.csv` | One row for each UTC hour, 15 to 31 December. Counts of the blocks read, not of the whole hour |
| `minutes.csv` | One row for each minute, all blocks, 24 December, 15:50 to 16:09 |
| `daily.csv` | One row for each full day, scaled to the whole day, with the 95% margin |
| `read_blocks.py`, `make_numbers.py` | Read the blocks again and make the tables |

Columns: `group_*` is the group above, `service_payments_*` counts payments to the service address, which are not in `group_transfers`. `group_burned_trx` is TRX burned for energy.

**Sample.** Six random blocks of each hour, 45 for each hour from 12:00 to 20:59 on 24 December, 2,709 in all, from the public node tron-rpc.publicnode.com. The daily numbers add up the hours, 1,200 blocks each. The margin comes from the spread between the blocks of an hour. Free nodes keep receipts for about 30 days, so check it before the end of January 2027. A new run ends with the present hour, so its last day and its random blocks differ.

```bash
python3 read_blocks.py && python3 make_numbers.py
```

## Who publishes this

[Tronergy](https://tronergy.io) rents TRON energy, so this change brings us customers. The explanation for users is at https://tronergy.io/usdt-fee-13-trx. Data: CC BY 4.0, credit Tronergy.
