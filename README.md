# How much TRON energy is paid by burning TRX, day by day

[Русский](#русский) | [中文](#中文) | [daily.csv](data/daily.csv) | [daily.json](data/daily.json)

A transaction with a smart contract, such as sending USDT, needs energy. A sender without energy pays by burning TRX. This list shows how much of all energy on TRON was paid that way on each day since 1 January 2025.

<!-- today:en -->
On **2026-12-31** burning paid for **13.26%** of all energy used on TRON, about 2,333,351 TRX. Last 7 days: 14.1%. The 7 days before: 8.7%.
<!-- end -->

![Share of TRON energy paid by burning TRX, last 180 days](chart.svg)

## Use it

```bash
curl -s https://raw.githubusercontent.com/Tronergy/tron-burn-share/main/data/daily.csv | tail -5
python3 burn_share.py update                      # read new days yourself, no key
python3 burn_share.py sample 2026-12-29           # check one day from 400 random blocks
```

| Column | Meaning |
| --- | --- |
| `day` | UTC day |
| `burn_share_pct` | `energy_burned` as a percentage of `energy_total` |
| `energy_total` | All energy used on that day |
| `energy_burned` | Energy paid by burning TRX. The rest came from staked TRX |
| `trx_burned` | `energy_burned` at the network price: 210 sun up to 29 August 2025, 100 sun since |
| `source` | `tronscan`, or `sample of N blocks` when TronScan had no number yet |

## Where the numbers come from

The series is the daily energy split of [TronScan](https://tronscan.org/#/data/charts2/trx/energyConsume). A job reads it once a day and reads the last 10 days again. When TronScan has no number for a day, the script reads random whole blocks from a public node, and the source column says so. TronScan's number replaces the sample later.

We compared both ways on three days of 2026 with 400 blocks each:

| Day | TronScan | Sample |
| --- | ---: | ---: |
| 22 December | 9.18% | 9.26% |
| 29 December | 15.80% | 16.13% |
| 30 December | 16.18% | 17.11% |

## The end of December 2026

`transfer_study.py` reads 480 random blocks of a day and counts successful direct USDT transfers. "Full fee" means that the sender burned TRX for all the energy.

| Day, 2026 | Transfers read | Full fee | 95% range | Transfers under 10 USDT, whole day |
| --- | ---: | ---: | ---: | ---: |
| Tue 22 December | 39,950 | 8.0% | 7.6 to 8.5 | 321,000 |
| Wed 23 December | 39,567 | 8.5% | 7.7 to 9.7 | 330,000 |
| Tue 29 December | 36,337 | 15.3% | 14.4 to 16.1 | 120,000 |
| Wed 30 December | 37,477 | 15.5% | 14.3 to 16.8 | 118,000 |

Two things happened. Many ordinary senders began to burn for the full energy, from Monday 28 December. And a large flow of small transfers that got its energy from staked TRX stopped on 24 December, so the total fell. On 29 December the lost flow explains about one of the 6.6 points of the rise. The end of a year also brings more burning: in 2025 the share went from 9.4% on Sunday 28 December to 14.5% on Monday 29 December. No single sender explains it. For the cause, see the next chapter.

## The month of December 2026: TRX burned to send USDT

<!-- month:en -->
**2026-12-01 to 2026-12-31:** plain USDT transfers burned about **53,343,000 TRX** for energy (95% margin ±837,000). That is 95.0% of all TRX burned for contract energy (55,908,000 TRX). 6,867,000 of 67,519,000 transfers burned (10.2%), 7.77 TRX on average, middle value 6.43 TRX. Failed transfers burned 155,000 TRX more (±20,000).
<!-- end month -->

A plain transfer is a direct call of `transfer` on the USDT contract. We read ten random blocks of every hour and took the fees from the receipts, so these are estimates with a margin. The sum for all contracts is the daily series above.

**Why burning rose.** On 24 December at about 16:00 UTC a fee service used by what looks like one wallet program almost stopped on the chain. Payments to it fell from about 76,000 a day to none in our sample. Since then the users of that program add about 130,000 full-fee transfers a day (±5,000). The whole chain added about 142,000 (±26,000). This compares the last five working days before with 28 to 30 December. The numbers are under `rise` in `report.json`. We recognise the program by the form of its transactions. We have not proven which program it is. Hour by hour, with its own sample: [wallet-fee-2026-12-24](wallet-fee-2026-12-24).

| File | Content |
| --- | --- |
| [report.json](data/2026-12/report.json) | Every number of the report with its margin |
| [days.csv](data/2026-12/days.csv) | One line for each day |
| [blocks.csv](data/2026-12/blocks.csv) | The blocks that we read, so that you can compute the sums again |
| [check.json](data/2026-12/check.json) | The estimate against two hours that we read block by block |

- Transfers inside other contracts (exchanges, bridges, payment contracts, `transferFrom`) are not in the USDT number. Bandwidth has its own line in `report.json`.
- The top senders are addresses in our sample. One owner can have many addresses. We publish no address.
- `rent` uses the [public price history](https://github.com/Tronergy/tron-energy-price-history) of one seller, us, and only the hours that it covers. Nobody has shown that so much energy was for sale at that price.
- To read the month yourself: `python3 month_report.py read 2026-12 --state FOLDER`, then `build`. Free nodes keep receipts for about 30 days.

## Limits

- A burned share says nothing about what senders paid for rented energy.
- The network changed the price during 29 August 2025. That day is counted at 210 sun.
- A sample of 400 blocks can miss by about one percentage point.
- TRX burned for bandwidth, account activation and other fees is not in these numbers.

## Quote it

"Tronergy, tron-burn-share, data from TronScan", with the link to this page. The data is under [CC BY 4.0](data/LICENSE), the code under [MIT](LICENSE).

We are [Tronergy](https://tronergy.io). We rent TRON energy, so a high burned share is good for our business. Check the numbers with the script.

## Русский

Перевод USDT и любой вызов смарт-контракта в сети TRON требует энергии. Если энергии нет, отправитель платит сжиганием TRX. Здесь видно, какую долю всей энергии оплатили сжиганием в каждый день с 1 января 2025 года.

<!-- today:ru -->
**2026-12-31** сжигание TRX оплатило **13.26%** всей энергии в сети TRON, около 2,333,351 TRX. За последние 7 дней: 14.1%. За 7 дней до них: 8.7%.
<!-- end -->

Декабрь 2026 года, сколько TRX сожгли переводы USDT ([данные](data/2026-12)):

<!-- month:ru -->
**С 2026-12-01 по 2026-12-31:** обычные переводы USDT сожгли за энергию около **53,343,000 TRX** (погрешность ±837,000, 95%). Это 95.0% всех TRX, сожжённых за энергию контрактов (55,908,000 TRX). TRX сжигали 6,867,000 переводов из 67,519,000 (10.2%), в среднем 7.77 TRX, медиана 6.43 TRX. Неудачные переводы сожгли ещё 155,000 TRX (±20,000).
<!-- end month -->

- Данные: дневная статистика энергии TronScan. Если за день её ещё нет, скрипт оценивает долю по 400 случайным блокам и пишет это в столбце `source`.
- Проверить день самому: `python3 burn_share.py sample 2026-12-29`. Ключ не нужен.
- Доля не показывает, сколько отправители заплатили за аренду энергии.
- При цитировании укажите: «Tronergy, tron-burn-share, данные TronScan», и ссылку на эту страницу.

Мы сдаём энергию TRON в аренду, поэтому высокая доля сжигания нам выгодна. Проверяйте цифры скриптом.

## 中文

在 TRON 上转 USDT 或调用任何智能合约都需要能量。钱包没有能量时，网络会燃烧 TRX 来支付。这里列出自 2025 年 1 月 1 日起，每天有多少能量是通过燃烧 TRX 支付的。

<!-- today:zh -->
**2026-12-31**，TRON 网络消耗的能量中有 **13.26%** 通过燃烧 TRX 支付，约 2,333,351 TRX。最近 7 天：14.1%。再往前 7 天：8.7%。
<!-- end -->

2026 年 12 月，USDT 转账燃烧了多少 TRX（[数据](data/2026-12)）：

<!-- month:zh -->
**2026-12-01 至 2026-12-31：** 普通 USDT 转账为能量燃烧了约 **53,343,000 TRX**（95% 误差 ±837,000），占全部合约能量燃烧量（55,908,000 TRX）的 95.0%。67,519,000 笔转账中有 6,867,000 笔燃烧了 TRX（10.2%），平均 7.77 TRX，中位数 6.43 TRX。失败的转账另外燃烧了 155,000 TRX（±20,000）。
<!-- end month -->

- 数据来自 TronScan 的每日能量统计。当天数据尚未公布时，脚本用 400 个随机区块估算，并在 `source` 列注明。
- 自行核对某一天：`python3 burn_share.py sample 2026-12-29`，不需要密钥。
- 这个比例不包含用户租赁能量的花费。
- 引用时请注明“Tronergy, tron-burn-share，数据来自 TronScan”，并附上本页链接。

我们出租 TRON 能量，燃烧比例高对我们的业务有利，请用脚本自行核对。
