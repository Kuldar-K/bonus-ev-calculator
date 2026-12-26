# Methodology

## Inputs

```
bonus     = deposit * match%                 capped at --bonus-cap
turnover  = bonus * WR                       --basis bonus      (default)
          = (deposit + bonus) * WR           --basis deposit
          = WR                               --basis flat
edge      = 1 - RTP
edge_loss = turnover * edge
```

`--rtp` accepts `96` or `0.96`; `normalise_rtp` converts either to a fraction.

## Closed form

The withdrawal rule depends on the structure. From `linear_cashout`:

```python
def linear_cashout(structure, deposit, bonus, turnover, rtp, max_cashout=None):
    edge_loss = turnover * (1.0 - rtp)

    if structure == "cashable":
        return _cap(deposit + bonus - edge_loss, max_cashout)

    if structure == "sticky":
        balance = deposit + bonus - edge_loss
        return _cap(max(balance - bonus, 0.0), max_cashout)

    if structure == "parachute":
        cash_balance = deposit - edge_loss
        if cash_balance > 0:
            return _cap(cash_balance, max_cashout)
        return _cap(max(bonus - edge_loss, 0.0), max_cashout)
```

| Structure | Cashout | EV |
| --- | --- | --- |
| `cashable` | `deposit + bonus - edge_loss` | `bonus - turnover * (1 - RTP)` |
| `sticky` | `max(deposit - edge_loss, 0)` | `cashout - deposit` |
| `parachute` | `deposit - edge_loss` if positive, else `max(bonus - edge_loss, 0)` | `cashout - deposit` |

`EV = cashout - deposit`. A cashable bonus at 100% match is worth claiming when `WR < 1 / (1 - RTP)` — 25x at 96% RTP, 100x at 99%. The tool prints that break-even turnover for every run, including the non-cashable structures where the linear model no longer describes a real player.

With `--max-cashout C` the cashout is capped at `C` in every structure. A bonus cap of zero or omitted means no cap.

## Monte Carlo

Each round stakes `bet` and returns `bet * payout` with probability `RTP / payout`, otherwise nothing:

```
p_win     = min(1, max(0, RTP / payout))
balance  += stake * (payout - 1)     on a win
balance  -= stake                    on a loss
E[change] = stake * (RTP - 1) = -stake * edge
```

The win probability is set from the RTP, so the edge is exact at every payout and `--payout` changes variance without changing expected return. The inner loop caps the final round at the turnover still outstanding and goes all-in when the balance is below the stake:

```python
def _play(balance, turnover, bet, q, payout, uniform):
    remaining = turnover
    while remaining > EPS:
        stake = bet if bet < remaining else remaining
        if balance < stake:
            stake = balance
        if stake <= EPS:
            return 0.0, False
        if uniform() < q:
            balance += stake * (payout - 1.0)
        else:
            balance -= stake
        remaining -= stake
        if balance <= EPS and remaining > EPS:
            return 0.0, False
    return balance, True
```

Reported fields per run: `ev`, `ev_per_deposit`, 95% CI (`1.959963984540054 * stderr`), `median_cashout`, `profit_rate`, `completion_rate`, `bust_rate` and `cap_impact`. A trial counts as completed when the turnover was met, busted when the paid cashout is zero, and profitable when the paid cashout exceeds the deposit.

For a `parachute` bonus the simulation first plays the deposit freely until `deposit * target_multiple` or ruin; if the cash is gone, the bonus activates as sticky credit and the turnover requirement applies to it.

## Why the two numbers differ

The balance is a martingale minus a drift, so exactly:

```
E[final balance] = start - edge * E[total staked]
```

A player who busts stops staking, so `E[total staked]` is below the nominal turnover and the realised cost is below `turnover * edge`. The closed form assumes the full requirement is always wagered; the simulation does not. As the stake shrinks the two converge.

## Scope

The round model is a two-outcome bet, so it prices ruin and caps without modelling the per-spin distribution of any particular slot or table game; `--payout` only changes variance. Game contribution weights are outside the script: a 40x requirement on a 96% RTP game is not 40x on a 99% RTP game, so `--rtp` is where those weights enter, one game at a time.
