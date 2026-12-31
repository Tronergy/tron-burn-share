# How much TRON energy is paid by burning TRX, day by day

[Русский](#русский) | [中文](#中文) | [daily.csv](data/daily.csv) | [daily.json](data/daily.json)

A transaction with a smart contract, such as sending USDT, needs energy. A sender without energy pays by burning TRX. This list shows how much of all energy on TRON was paid that way on each day since 1 January 2025.

<!-- today:en -->
On **2026-12-30** burning paid for **16.18%** of all energy used on TRON, about 3,118,038 TRX. Last 7 days: 13.6%. The 7 days before: 8.4%.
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

Two things happened. Many ordinary senders began to burn for the full energy, from Monday 28 December. And a large flow of small transfers that got its energy from staked TRX stopped on 24 December, so the total fell. On 29 December the lost flow explains about one of the 6.6 points of the rise. The end of a year also brings more burning: in 2025 the share went from 9.4% on Sunday 28 December to 14.5% on Monday 29 December. We do not know why so many senders had no energy. No single sender explains it.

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
**2026-12-30** сжигание TRX оплатило **16.18%** всей энергии в сети TRON, около 3,118,038 TRX. За последние 7 дней: 13.6%. За 7 дней до них: 8.4%.
<!-- end -->

- Данные: дневная статистика энергии TronScan. Если за день её ещё нет, скрипт оценивает долю по 400 случайным блокам и пишет это в столбце `source`.
- Проверить день самому: `python3 burn_share.py sample 2026-12-29`. Ключ не нужен.
- Доля не показывает, сколько отправители заплатили за аренду энергии.
- При цитировании укажите: «Tronergy, tron-burn-share, данные TronScan», и ссылку на эту страницу.

Мы сдаём энергию TRON в аренду, поэтому высокая доля сжигания нам выгодна. Проверяйте цифры скриптом.

## 中文

在 TRON 上转 USDT 或调用任何智能合约都需要能量。钱包没有能量时，网络会燃烧 TRX 来支付。这里列出自 2025 年 1 月 1 日起，每天有多少能量是通过燃烧 TRX 支付的。

<!-- today:zh -->
**2026-12-30**，TRON 网络消耗的能量中有 **16.18%** 通过燃烧 TRX 支付，约 3,118,038 TRX。最近 7 天：13.6%。再往前 7 天：8.4%。
<!-- end -->

- 数据来自 TronScan 的每日能量统计。当天数据尚未公布时，脚本用 400 个随机区块估算，并在 `source` 列注明。
- 自行核对某一天：`python3 burn_share.py sample 2026-12-29`，不需要密钥。
- 这个比例不包含用户租赁能量的花费。
- 引用时请注明“Tronergy, tron-burn-share，数据来自 TronScan”，并附上本页链接。

我们出租 TRON 能量，燃烧比例高对我们的业务有利，请用脚本自行核对。
