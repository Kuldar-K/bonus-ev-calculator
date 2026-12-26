# Sweeps and results

All figures below were produced by `bonus_ev.py` with its defaults: 10,000 Monte Carlo trials, seed 42, payout 2.0x, and a stake of `turnover / 2000` unless `--bet` is given.

## Closed form versus Monte Carlo

`--deposit 100 --match 100 --wager 40 --rtp 96`:

| Quantity | Closed form | Monte Carlo |
| --- | ---: | ---: |
| Expected value | -$60.00 | -$42.08 ± $1.30 |
| EV per $1 deposited | -$0.60 | -$0.42 |
| Completion rate | assumed 100% | 58.9% |
| Bust rate | assumed 0% | 41.1% |
| Median cashout | — | $36.00 |
| Profit probability | — | 24.3% |

The gap is the absorption term: `E[final balance] = start - edge * E[total staked]`, and a player who busts stops staking.

## Stake sweep

Same bonus, same seed, different `--bet`:

| Stake | Rounds | Monte Carlo EV | Completion | Bust |
| ---: | ---: | ---: | ---: | ---: |
| $1 | 4,000 | -$50.01 | 68.9% | 31.1% |
| $2 | 2,000 | -$42.08 | 58.9% | 41.1% |
| $4 | 1,000 | -$30.77 | 51.0% | 49.0% |
| $8 | 500 | -$17.39 | 43.0% | 57.0% |
| $20 | 200 | +$2.64 | 33.3% | 67.0% |
| $50 | 80 | +$24.09 | 24.3% | 76.1% |

As the stake grows, ruin gets more likely and the loss is truncated more often; the capped downside is what turns the expectation positive, at the cost of a 76% bust rate on the last row. This is a property of the absorption boundary under the two-outcome round model, not a strategy.

## Structures

| Case | Structure | Closed-form EV | Monte Carlo EV | Profit prob. | Completion | Bust |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| $500, 150% match, cap $1,000, 35x, 96% RTP | sticky | -$500.00 | -$445.14 ± $3.16 | 3.5% | 54.6% | 81.9% |
| $100, 200% match, 30x, 97% RTP, target 1.5x | parachute | -$80.00 | -$46.31 ± $1.39 | 34.3% | 62.1% | 61.1% |
| $100, 100% match, 20x, 99% RTP, max cashout $250 | cashable | +$80.00 | +$79.29 ± $0.82 | 96.3% | 100.0% | 0.0% |

In the capped case the uncapped closed form is `+$80.00`, and the cap removes a measured `$1.05` from the mean cashout (`Cap impact`, computed on the same sample).

## Break-even turnover

A cashable bonus at 100% match has positive closed-form EV while `turnover < bonus / edge`. The CLI reports this as `Break-even turnover` and as a multiple of the bonus:

| RTP | Edge | Break-even multiple |
| ---: | ---: | ---: |
| 96% | 4% | 25.0x |
| 98% | 2% | 50.0x |
| 99% | 1% | 100.0x |

The printed break-even also appears for sticky and parachute structures, where it is a property of the linear model rather than a threshold for the simulated outcome.

## Notebook

`notebooks/demo.ipynb` reproduces the EV-versus-wagering curves, the stake sweep and the max-cashout sweep with charts:

<https://colab.research.google.com/github/Kuldar-K/bonus-ev-calculator/blob/main/notebooks/demo.ipynb>
