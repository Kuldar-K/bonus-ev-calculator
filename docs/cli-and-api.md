# CLI and API

## Entry points

```bash
pip install bonus-ev-calculator
bonus-ev --deposit 100 --match 100 --wager 40 --rtp 96
```

The module is `bonus_ev`; `python3 bonus_ev.py …` from a clone is identical. `--version` prints the version, `--help` lists the flags.

## Flags

| Flag | Default | Meaning |
| --- | --- | --- |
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

Structure aliases are accepted: `cash`, `non-sticky`, `nonsticky`, `second-chance`, `phantom`, `non-cashable`, `noncashable`. Basis aliases: `x`, `total`, `deposit+bonus`, `amount`.

Exit codes: `0` on success, `2` on an invalid argument. Invalid input is reported on stderr, never as a partial result.

## Examples with verified output

### Cashable, 40x bonus wagering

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

### Sticky, 150% match with a bonus cap

```console
$ python3 bonus_ev.py --deposit 500 --match 150 --wager 35 --rtp 96 --bonus-cap 1000 --bonus-type sticky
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

### Parachute

```console
$ python3 bonus_ev.py --deposit 100 --match 200 --wager 30 --rtp 97 --bonus-type parachute --target 1.5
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

`--target` is the multiple of the deposit at which a parachute player walks away and forfeits the bonus; it only affects the parachute structure.

### Max cashout

```console
$ python3 bonus_ev.py --deposit 100 --match 100 --wager 20 --rtp 99 --max-cashout 250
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

`Cap impact` is the difference between the capped and uncapped cashout measured on the same sample, so it isolates the cost of the cap from sampling noise; it is always zero or negative.

## JSON output

```bash
python3 bonus_ev.py --deposit 100 --wager 40 --rtp 96 --json | python3 -c "import json,sys; d=json.load(sys.stdin); print(json.dumps({'ev': d['closed_form']['ev'], 'turnover': d['derived']['turnover'], 'mc_ev': round(d['monte_carlo']['ev'], 2), 'bust_rate': round(d['monte_carlo']['bust_rate'], 3)}, indent=2))"
```

```json
{
  "ev": -60.0,
  "turnover": 4000.0,
  "mc_ev": -42.08,
  "bust_rate": 0.411
}
```

Top-level keys: `version`, `inputs`, `derived`, `closed_form`, `monte_carlo`. `monte_carlo` is `null` when `--trials 0`.

## Library API

```python
import bonus_ev

report = bonus_ev.analyse(
    deposit=100, match_percent=100, wagering=40, basis="bonus", rtp=0.96,
    bonus_cap=None, max_cashout=None, structure="cashable",
    trials=10000, seed=42, bet=None, payout=2.0, target_multiple=2.0,
)
report["closed_form"]["ev"]        # -60.0
report["monte_carlo"]["ev"]        # -42.08
print(bonus_ev.format_report(report))

bonus_ev.bonus_amount(100, 100, None)                 # 100.0
bonus_ev.required_turnover(100, 100, 40, "bonus")     # 4000
bonus_ev.linear_ev("cashable", 100, 100, 4000, 0.96)  # -60.0 (raw float, e.g. -60.00000000000014)
bonus_ev.linear_ev("sticky", 500, 750, 26250, 0.96)   # -500.0

# analyse() rounds floats in the returned report
```

| Function | Purpose |
| --- | --- |
| `normalise_structure`, `normalise_basis`, `normalise_rtp` | Input normalisation and alias handling |
| `bonus_amount(deposit, match_percent, bonus_cap)` | Bonus after match and cap |
| `required_turnover(deposit, bonus, wagering, basis)` | Turnover for a basis |
| `linear_cashout(structure, deposit, bonus, turnover, rtp, max_cashout=None)` | Closed-form withdrawable amount |
| `linear_ev(...)` | `linear_cashout - deposit` |
| `monte_carlo(structure, deposit, bonus, turnover, rtp, trials, seed, bet, payout=2.0, max_cashout=None, target_multiple=2.0)` | Distribution summary |
| `analyse(...)` | Both layers as a JSON-ready report |
| `format_report(report)` | Human-readable block |

## Tests

```bash
python3 -m unittest discover -s tests -v    # 63 tests, under a second
```

The simulation is checked against analytic identities rather than frozen numbers: a zero-edge game must return exactly the bonus, a single round must return `bonus - edge`, and a sticky bonus at zero edge must never lose money.
