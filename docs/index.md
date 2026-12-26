# Bonus EV Calculator

Expected value, house-edge loss and ruin odds for deposit bonuses. One file, standard library only, Python 3.8+, MIT licensed.

Every run reports two numbers: a **closed form** that prices the wagering requirement at the house edge, and a **seeded Monte Carlo** that plays the bonus out bet by bet, so ruin and cashout caps are priced instead of assumed away.

## Install

```bash
pip install bonus-ev-calculator
bonus-ev --deposit 100 --wager 40 --rtp 96
```

Or run from a clone with nothing installed:

```bash
python3 bonus_ev.py --deposit 100 --match 100 --wager 40 --rtp 96
```

## Quickstart output

```console
$ python3 bonus_ev.py --deposit 100 --match 100 --wager 40 --rtp 96
bonus-ev-calculator 1.0.1
structure: CASHABLE

Inputs
  Deposit                 $100.00
  Bonus                   $100.00  (100% match)
  Turnover required       $4,000.00  (40x bonus)
  RTP                     96.00%
  House edge              4.00%
  Expected edge loss      $160.00

Closed form (turnover model)
  Expected value          -$60.00
  EV per $1 deposited     -$0.60
  Break-even turnover     $2,500.00  (25.0x)

Monte Carlo (10,000 trials, seed 42)
  Bet size                $2.00  (2000 rounds, 2.00x payout)
  Expected value          -$42.08  +/- $1.30 (95% CI)
  Median cashout          $36.00
  Profit probability      24.3%
  Completion rate         58.9%
  Bust rate               41.1%
```

## Repository layout

| Path | Contents |
| --- | --- |
| `bonus_ev.py` | CLI and library: closed form, Monte Carlo, report formatter |
| `tests/test_bonus_ev.py` | 63 unit tests, standard library only |
| `notebooks/demo.ipynb` | Executed notebook: EV curves, stake sweep, cashout cap |

## Models in one line each

- Closed form: `EV = bonus - turnover * (1 - RTP)` for a cashable bonus; sticky and parachute apply their own withdrawal rules.
- Monte Carlo: each round stakes `bet` and returns `bet * payout` with probability `RTP / payout`, otherwise nothing, until the turnover is met or the balance is gone.

## Archive, citation and companion tools

- Source code (MIT): <https://github.com/Kuldar-K/bonus-ev-calculator>
- Zenodo archive, concept DOI: <https://doi.org/10.5281/zenodo.25626761> — release v1.0.2: <https://doi.org/10.5281/zenodo.25626762>
- Software Heritage snapshot: `swh:1:snp:6dc914987fbeb3a15662307e1d2bd2fb0a329850`
- Browser demo (Pyodide): <https://huggingface.co/spaces/Kuldar-K/bonus-ev-calculator>
- Interactive calculator: <https://cryptogambling.best/tools/bonus-ev-calculator/>
- Colab notebook: <https://colab.research.google.com/github/Kuldar-K/bonus-ev-calculator/blob/main/notebooks/demo.ipynb>
