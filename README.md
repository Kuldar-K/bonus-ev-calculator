# bonus-ev-calculator

[![Docs](https://readthedocs.org/projects/bonus-ev-calculator/badge/?version=latest)](https://bonus-ev-calculator.readthedocs.io/en/latest/)
[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Kuldar-K/bonus-ev-calculator/blob/main/notebooks/demo.ipynb)

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25626761.svg)](https://doi.org/10.5281/zenodo.25626761)

[![PyPI](https://img.shields.io/pypi/v/bonus-ev-calculator.svg)](https://pypi.org/project/bonus-ev-calculator/)

Expected value, house-edge loss and ruin odds for casino deposit bonuses. One
file, standard library only, Python 3.8+.

Every run reports two numbers:

- a **closed form** that prices the wagering requirement at the house edge, and
- a **seeded Monte Carlo** that plays the bonus out bet by bet, so ruin and
  cashout caps are priced instead of assumed away.

Documentation: https://bonus-ev-calculator.readthedocs.io/en/latest/ — the executed notebook `notebooks/demo.ipynb` reproduces the EV curves and sweeps below.

```bash
python3 bonus_ev.py --deposit 100 --match 100 --wager 40 --rtp 96
```

```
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

## Install

```bash
pip install bonus-ev-calculator
bonus-ev --deposit 100 --wager 40 --rtp 96
```

That is the whole install: no dependencies, no network access at runtime, no
telemetry, no config files. Requires Python 3.8 or newer.

Prefer to read the source first? The same script runs straight from a clone,
with nothing installed:

```bash
git clone https://github.com/Kuldar-K/bonus-ev-calculator.git
cd bonus-ev-calculator
python3 bonus_ev.py --help
```

## Formulas

### Inputs

```
bonus     = deposit * match%                 capped at --bonus-cap
turnover  = bonus * WR                       --basis bonus   (default)
          = (deposit + bonus) * WR           --basis deposit
          = WR                               --basis flat
edge      = 1 - RTP
edge_loss = turnover * edge
```

### Closed form

The cashout rule depends on how the bonus is structured.

**cashable** — the bonus converts to withdrawable cash once the requirement is
met. This is the textbook deposit-bonus model:

```
cashout = deposit + bonus - edge_loss
EV      = bonus - (turnover * (1 - RTP))
```

**sticky** — the bonus is never withdrawable and is stripped at cashout, so your
loss cannot exceed the deposit:

```
cashout = max(deposit + bonus - edge_loss - bonus, 0)
        = max(deposit - edge_loss, 0)
```

**parachute** (non-sticky) — your cash is played first and may be withdrawn at
any time, with the bonus forfeited. The bonus only activates once the cash is
gone, and then behaves like a sticky bonus:

```
cashout = deposit - edge_loss                  if that is positive
        = max(bonus - edge_loss, 0)            otherwise
```

With `--max-cashout C` the cashout is capped at `C` in every structure, and the
bonus cap follows the same convention as the browser tool: zero or omitted
means no cap.

`EV = cashout - deposit`. A bonus is worth claiming when `EV > 0`, which for a
cashable bonus at 100% match means `WR < 1 / (1 - RTP)` — 25x at 96%, 100x at
99%.

### Monte Carlo

Each round stakes `bet` and returns `bet * payout` with probability
`RTP / payout`, otherwise nothing:

```
p_win        = RTP / payout
balance     += stake * (payout - 1)      on a win
balance     -= stake                     on a loss
E[change]    = stake * (RTP - 1) = -stake * edge
```

The edge is exact at every payout, so `--payout` changes variance without
changing RTP. Rounds continue until the turnover is met or the balance is gone;
the final round is capped by the turnover still outstanding, and a balance below
the stake is bet all-in. `completion rate` is the share of trials that finished
the requirement, `bust rate` the share that ended with nothing to withdraw.

The default stake is `turnover / 2000`. The seed is fixed at `42`, so the same
inputs always produce the same output.

## Why the two numbers differ

The simulation prints a smaller loss than the closed form above (-$42.08 against
-$60.00). That is not a bug, and it is not rounding.

The balance is a martingale minus a drift, so exactly:

```
E[final balance] = start - edge * E[total staked]
```

A player who busts stops staking, so `E[total staked]` is below the nominal
turnover and the realised cost is below `turnover * edge`. The closed form
assumes the full requirement is always wagered; the simulation does not. As the
stake shrinks the two converge — at a large enough stake the loss is capped
twice as hard and the figure can even turn positive, which is the well-known
reason a capped-downside bonus rewards aggressive staking.

Same bonus, different stakes:

| Stake | Rounds | Monte Carlo EV | Completion | Bust |
|------:|-------:|---------------:|-----------:|-----:|
|    $1 |  4,000 |         -$50.01 |      68.9% | 31.1% |
|    $2 |  2,000 |         -$42.08 |      58.9% | 41.1% |
|    $4 |  1,000 |         -$30.77 |      51.0% | 49.0% |
|    $8 |    500 |         -$17.39 |      43.0% | 57.0% |
|   $20 |    200 |           +$2.64 |      33.3% | 67.0% |
|   $50 |     80 |          +$24.09 |      24.3% | 76.1% |

## Structures

```bash
python3 bonus_ev.py --deposit 500 --match 150 --wager 35 --rtp 96 --bonus-cap 1000 --bonus-type sticky
```

```
bonus-ev-calculator 1.0.1
structure: STICKY

Inputs
  Deposit                 $500.00
  Bonus                   $750.00  (150% match)
  Turnover required       $26,250.00  (35x bonus)
  RTP                     96.00%
  House edge              4.00%
  Expected edge loss      $1,050.00

Closed form (turnover model)
  Expected value          -$500.00
  EV per $1 deposited     -$1.00
  Break-even turnover     $18,750.00  (25.0x)

Monte Carlo (10,000 trials, seed 42)
  Bet size                $13.12  (2000 rounds, 2.00x payout)
  Expected value          -$445.14  +/- $3.16 (95% CI)
  Median cashout          $0.00
  Profit probability      3.5%
  Completion rate         54.6%
  Bust rate               81.9%
```

A parachute is the opposite trade: your cash is never locked, but the bonus is
only a second chance.

```bash
python3 bonus_ev.py --deposit 100 --match 200 --wager 30 --rtp 97 --bonus-type parachute --target 1.5
```

```
bonus-ev-calculator 1.0.1
structure: PARACHUTE

Inputs
  Deposit                 $100.00
  Bonus                   $200.00  (200% match)
  Turnover required       $6,000.00  (30x bonus)
  RTP                     97.00%
  House edge              3.00%
  Expected edge loss      $180.00

Closed form (turnover model)
  Expected value          -$80.00
  EV per $1 deposited     -$0.80
  Break-even turnover     $6,666.67  (33.3x)

Monte Carlo (10,000 trials, seed 42)
  Bet size                $3.00  (2000 rounds, 2.00x payout)
  Expected value          -$46.31  +/- $1.39 (95% CI)
  Median cashout          $0.00
  Profit probability      34.3%
  Completion rate         62.1%
  Bust rate               61.1%
```

`--target` is the multiple of the deposit at which a parachute player walks away
and forfeits the bonus; it only affects the parachute structure.

## Cashout caps

```bash
python3 bonus_ev.py --deposit 100 --match 100 --wager 20 --rtp 99 --max-cashout 250
```

```
bonus-ev-calculator 1.0.1
structure: CASHABLE

Inputs
  Deposit                 $100.00
  Bonus                   $100.00  (100% match)
  Turnover required       $2,000.00  (20x bonus)
  RTP                     99.00%
  House edge              1.00%
  Expected edge loss      $20.00
  Max cashout             $250.00
  Max profit              $150.00

Closed form (turnover model)
  Expected value          +$80.00
  EV per $1 deposited     +$0.80
  Break-even turnover     $10,000.00  (100.0x)

Monte Carlo (10,000 trials, seed 42)
  Bet size                $1.00  (2000 rounds, 2.00x payout)
  Expected value          +$79.29  +/- $0.82 (95% CI)
  Median cashout          $180.00
  Profit probability      96.3%
  Completion rate         100.0%
  Bust rate               0.0%
  Cap impact              -$1.05
```

`Cap impact` is the difference between the capped and uncapped cashout measured
on the same sample, so it isolates the cost of the cap from sampling noise. It
is always zero or negative.

## Options

| Flag | Default | Meaning |
|------|---------|---------|
| `--deposit` | required | Amount you deposit |
| `--match` | `100` | Bonus match in percent |
| `--bonus-cap` | none | Maximum bonus credited |
| `--wager` | `40` | Wagering multiplier, or a flat amount with `--basis flat` |
| `--basis` | `bonus` | `bonus`, `deposit` (deposit + bonus) or `flat` |
| `--rtp` | `96` | Game RTP as `96` or `0.96` |
| `--bonus-type` | `cashable` | `cashable`, `sticky` or `parachute` |
| `--max-cashout` | none | Maximum you may withdraw |
| `--trials` | `10000` | Monte Carlo trials, `0` to skip the simulation |
| `--seed` | `42` | Monte Carlo seed |
| `--bet` | `turnover / 2000` | Stake per round |
| `--payout` | `2.0` | Payout per unit staked on a win |
| `--target` | `2.0` | Parachute walk-away multiple of the deposit |
| `--json` | off | Machine-readable output |
| `--version` | | Print the version |

Exit codes: `0` on success, `2` on an invalid argument. Invalid input is
reported on stderr, never as a partial result.

## JSON output

`--json` emits the full report — inputs, derived figures, the closed form and
every Monte Carlo field — so an agent or script never has to parse the table.

```bash
python3 bonus_ev.py --deposit 100 --wager 40 --rtp 96 --json | python3 -c "import json,sys; d=json.load(sys.stdin); print(json.dumps({'ev': d['closed_form']['ev'], 'turnover': d['derived']['turnover'], 'mc_ev': round(d['monte_carlo']['ev'], 2), 'bust_rate': round(d['monte_carlo']['bust_rate'], 3)}, indent=2))"
```

```
{
  "ev": -60.0,
  "turnover": 4000.0,
  "mc_ev": -42.08,
  "bust_rate": 0.411
}
```

The top-level keys are `version`, `inputs`, `derived`, `closed_form` and
`monte_carlo`. `monte_carlo` is `null` when `--trials 0`.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

63 tests, no dependencies, under a second. They cover the unit conversions, the
turnover bases, the browser calculator's worked examples, every structure, the
cashout cap, CLI exit codes, JSON round-trips, and seeded determinism. The
simulation is checked against analytic identities rather than frozen numbers: a
zero-edge game must return exactly the bonus (martingale with absorption at
zero), a single round must return `bonus - edge`, and a sticky bonus at zero
edge must never lose money by convexity.

## Browser version

The same closed-form model runs in the browser at
https://cryptogambling.best/tools/bonus-ev-calculator/ — same algebra, same
defaults, no install. The CLI adds the three structures, the cashout cap and the
simulation, none of which a page of arithmetic can express.

Live browser demo (runs the PyPI package locally via Pyodide): https://huggingface.co/spaces/Kuldar-K/bonus-ev-calculator

## License

MIT. See `LICENSE`.

## Citation

Archived on Zenodo: concept DOI (all versions) https://doi.org/10.5281/zenodo.25626761 — this release v1.0.2: https://doi.org/10.5281/zenodo.25626762
Archived source snapshot on Software Heritage: `swh:1:snp:6dc914987fbeb3a15662307e1d2bd2fb0a329850`
