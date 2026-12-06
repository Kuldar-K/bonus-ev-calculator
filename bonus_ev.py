#!/usr/bin/env python3
"""bonus_ev.py - expected value of a casino deposit bonus.

Zero dependencies, Python 3.8+, standard library only.

Two layers, both reported on every run:

1. Closed form ("turnover model"). The same algebra the browser calculator at
   https://cryptogambling.best/tools/bonus-ev-calculator/ uses:

       EV = bonus - turnover * (1 - RTP)

   It is linear: it prices turnover at the house edge and ignores ruin. For the
   cashable structure that is the exact textbook figure and it is what the
   browser tool prints. It is not a realistic figure when the required turnover
   dwarfs the balance, because a real player can lose the balance and stop.

2. Seeded Monte Carlo. A random walk over the actual balance, one bet at a
   time. It prices ruin, the max-cashout cap and the path-dependent parachute
   structure, and it reports completion and bust probabilities.

Bet model. Each round stakes `stake` and returns `stake * payout` with
probability `RTP / payout`, otherwise nothing. Expected return per unit staked
is exactly RTP, so the house edge is exact at every payout. `payout=2` is a
double-or-nothing round; raise it for more volatility.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from typing import Dict, List, Optional, Tuple

__version__ = "1.0.0"

STRUCTURES = ("cashable", "sticky", "parachute")

_STRUCTURE_ALIASES = {
    "cashable": "cashable",
    "cash": "cashable",
    "non-sticky": "parachute",
    "nonsticky": "parachute",
    "parachute": "parachute",
    "second-chance": "parachute",
    "sticky": "sticky",
    "phantom": "sticky",
    "non-cashable": "sticky",
    "noncashable": "sticky",
}

_BASIS_ALIASES = {
    "bonus": "bonus",
    "x": "bonus",
    "deposit": "deposit",
    "total": "deposit",
    "deposit+bonus": "deposit",
    "flat": "flat",
    "amount": "flat",
}

EPS = 1e-9


# --------------------------------------------------------------------------
# inputs
# --------------------------------------------------------------------------


def normalise_structure(value: str) -> str:
    key = value.strip().lower().replace("_", "-")
    if key not in _STRUCTURE_ALIASES:
        raise ValueError(
            "unknown bonus type %r; choose from cashable, sticky, parachute" % value
        )
    return _STRUCTURE_ALIASES[key]


def normalise_basis(value: str) -> str:
    key = value.strip().lower().replace(" ", "").replace("_", "-")
    if key not in _BASIS_ALIASES:
        raise ValueError(
            "unknown turnover basis %r; choose from bonus, deposit, flat" % value
        )
    return _BASIS_ALIASES[key]


def normalise_rtp(value: float) -> float:
    """Accept 96 (percent) or 0.96 (fraction) and return a fraction."""
    if value > 1.0:
        return value / 100.0
    return value


def bonus_amount(deposit: float, match_percent: float, bonus_cap: Optional[float]) -> float:
    """Bonus credited, after the match percentage and the bonus cap."""
    bonus = deposit * (match_percent / 100.0)
    if bonus_cap is not None and bonus_cap > 0:
        bonus = min(bonus, float(bonus_cap))
    return bonus


def required_turnover(deposit: float, bonus: float, wagering: float, basis: str) -> float:
    """Total amount that must be wagered before a withdrawal is allowed."""
    if basis == "bonus":
        return bonus * wagering
    if basis == "deposit":
        return (deposit + bonus) * wagering
    if basis == "flat":
        return wagering
    raise ValueError("unknown basis %r" % basis)


# --------------------------------------------------------------------------
# closed form
# --------------------------------------------------------------------------


def _cap(value: float, max_cashout: Optional[float]) -> float:
    if max_cashout is not None and max_cashout > 0:
        return min(value, float(max_cashout))
    return value


def linear_cashout(
    structure: str,
    deposit: float,
    bonus: float,
    turnover: float,
    rtp: float,
    max_cashout: Optional[float] = None,
) -> float:
    """Withdrawable amount under the turnover model.

    The whole balance drifts by -turnover * (1 - RTP) with no variance, then the
    structure's withdrawal rule is applied. For `cashable` this reduces to
    deposit + bonus - turnover * (1 - RTP), i.e. EV = bonus - turnover * (1 - RTP),
    which is the browser calculator's formula exactly.
    """
    edge_loss = turnover * (1.0 - rtp)

    if structure == "cashable":
        return _cap(deposit + bonus - edge_loss, max_cashout)

    if structure == "sticky":
        # The bonus principal is stripped at withdrawal, so only funds above it
        # are cashable and the loss cannot exceed the deposit.
        balance = deposit + bonus - edge_loss
        return _cap(max(balance - bonus, 0.0), max_cashout)

    if structure == "parachute":
        # Real cash is played first and may be withdrawn at any time; the bonus
        # only activates once the cash is gone and then behaves like a sticky.
        cash_balance = deposit - edge_loss
        if cash_balance > 0:
            return _cap(cash_balance, max_cashout)
        bonus_balance = bonus - edge_loss
        return _cap(max(bonus_balance, 0.0), max_cashout)

    raise ValueError("unknown structure %r" % structure)


def linear_ev(
    structure: str,
    deposit: float,
    bonus: float,
    turnover: float,
    rtp: float,
    max_cashout: Optional[float] = None,
) -> float:
    return linear_cashout(structure, deposit, bonus, turnover, rtp, max_cashout) - deposit


# --------------------------------------------------------------------------
# Monte Carlo
# --------------------------------------------------------------------------


def _play(
    balance: float,
    turnover: float,
    bet: float,
    q: float,
    payout: float,
    uniform,
) -> Tuple[float, bool]:
    """Wager `turnover` from `balance`, one `bet` at a time.

    Returns (final balance, completed). Completed is False when the balance was
    exhausted first. A final stake smaller than `bet` is allowed: the last round
    is capped by the turnover still outstanding, and an all-in is allowed when
    the balance is below the stake.
    """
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


def _play_to_target(
    balance: float,
    target: float,
    bet: float,
    q: float,
    payout: float,
    uniform,
    max_rounds: int = 500000,
) -> Tuple[float, bool]:
    """Play freely (no turnover requirement) until `target` or ruin.

    Used for the cash phase of a parachute bonus, where nothing is locked and
    the player may stop and withdraw whenever they like.
    """
    rounds = 0
    while rounds < max_rounds:
        if balance >= target:
            return balance, True
        stake = bet if bet < balance else balance
        if stake <= EPS:
            return 0.0, False
        if uniform() < q:
            balance += stake * (payout - 1.0)
        else:
            balance -= stake
        if balance <= EPS:
            return 0.0, False
        rounds += 1
    return balance, False


def monte_carlo(
    structure: str,
    deposit: float,
    bonus: float,
    turnover: float,
    rtp: float,
    trials: int,
    seed: int,
    bet: float,
    payout: float = 2.0,
    max_cashout: Optional[float] = None,
    target_multiple: float = 2.0,
) -> Dict[str, float]:
    """Simulate the bonus `trials` times and return the distribution summary."""
    if payout <= 1.0 + EPS:
        raise ValueError("payout must be greater than 1.0")
    if trials < 1:
        raise ValueError("trials must be at least 1")

    q = min(1.0, max(0.0, rtp / payout))
    rng = random.Random(seed)
    uniform = rng.random

    cashouts: List[float] = []
    uncapped: List[float] = []
    profits = 0
    completed = 0
    busted = 0

    for _ in range(trials):
        if structure == "parachute":
            # Phase 1: play the deposit with no requirement.
            cash_balance, hit_target = _play_to_target(
                deposit, deposit * target_multiple, bet, q, payout, uniform
            )
            if hit_target:
                raw = cash_balance
                done = True
            else:
                # Phase 2: cash is gone, the bonus activates as sticky credit.
                bonus_balance, done = _play(bonus, turnover, bet, q, payout, uniform)
                raw = max(bonus_balance - bonus, 0.0)
        else:
            balance, done = _play(deposit + bonus, turnover, bet, q, payout, uniform)
            if structure == "cashable":
                raw = balance
            else:  # sticky
                raw = max(balance - bonus, 0.0)

        paid = _cap(raw, max_cashout)
        uncapped.append(raw)
        cashouts.append(paid)
        if done:
            completed += 1
        if paid <= EPS:
            busted += 1
        if paid > deposit:
            profits += 1

    n = float(trials)
    mean_paid = sum(cashouts) / n
    mean_uncapped = sum(uncapped) / n
    ev = mean_paid - deposit

    # Standard error of the paid mean.
    if trials > 1:
        var = sum((c - mean_paid) ** 2 for c in cashouts) / (trials - 1)
        stderr = math.sqrt(var / trials)
    else:
        stderr = 0.0

    ordered = sorted(cashouts)
    mid = trials // 2
    if trials % 2:
        median = ordered[mid]
    else:
        median = (ordered[mid - 1] + ordered[mid]) / 2.0

    return {
        "trials": trials,
        "seed": seed,
        "bet": bet,
        "payout": payout,
        "win_probability": q,
        "mean_cashout": mean_paid,
        "median_cashout": median,
        "ev": ev,
        "ev_per_deposit": ev / deposit if deposit else 0.0,
        "stderr": stderr,
        "ci95": 1.959963984540054 * stderr,
        "profit_rate": profits / n,
        "completion_rate": completed / n,
        "bust_rate": busted / n,
        "cap_impact": mean_paid - mean_uncapped,
    }


# --------------------------------------------------------------------------
# report
# --------------------------------------------------------------------------


def analyse(
    deposit: float,
    match_percent: float = 100.0,
    wagering: float = 40.0,
    basis: str = "bonus",
    rtp: float = 0.96,
    bonus_cap: Optional[float] = None,
    max_cashout: Optional[float] = None,
    structure: str = "cashable",
    trials: int = 10000,
    seed: int = 42,
    bet: Optional[float] = None,
    payout: float = 2.0,
    target_multiple: float = 2.0,
) -> Dict[str, object]:
    """Run both layers and return a JSON-ready report."""
    if deposit <= 0:
        raise ValueError("deposit must be greater than zero")
    if wagering < 0:
        raise ValueError("wagering must be zero or greater")
    if not 0.0 < rtp <= 1.0:
        raise ValueError("rtp must be in (0, 1] or (0, 100]")
    if bonus_cap is not None and bonus_cap < 0:
        raise ValueError("bonus cap cannot be negative")
    if max_cashout is not None and max_cashout < 0:
        raise ValueError("max cashout cannot be negative")

    bonus = bonus_amount(deposit, match_percent, bonus_cap)
    raw_bonus = deposit * (match_percent / 100.0)
    cap_applied = bool(bonus_cap and bonus_cap > 0 and raw_bonus > float(bonus_cap) + EPS)
    turnover = required_turnover(deposit, bonus, wagering, basis)
    edge = 1.0 - rtp
    edge_loss = turnover * edge
    ev_closed = linear_ev(structure, deposit, bonus, turnover, rtp, max_cashout)

    if bet is None:
        # Default stakes the requirement across 2,000 equally sized bets. Small
        # enough to keep ruin rare (so the simulation converges on the closed
        # form), large enough to stay fast. Stake size is the strongest driver of
        # the ruin term: see the sensitivity example in README.md.
        bet = turnover / 2000.0 if turnover > 0 else 1.0
        if bet <= 0:
            bet = 1.0
    if bet <= 0:
        raise ValueError("bet must be greater than zero")

    report: Dict[str, object] = {
        "version": __version__,
        "inputs": {
            "deposit": deposit,
            "match_percent": match_percent,
            "bonus_cap": bonus_cap,
            "wagering": wagering,
            "basis": basis,
            "rtp": rtp,
            "bonus_type": structure,
            "max_cashout": max_cashout,
        },
        "derived": {
            "bonus": bonus,
            "bonus_cap_applied": cap_applied,
            "turnover": turnover,
            "turnover_multiple": (turnover / bonus) if bonus else 0.0,
            "house_edge": edge,
            "house_edge_loss": edge_loss,
            "breakeven_turnover": (bonus / edge) if edge > 0 else None,
            "breakeven_multiple": (1.0 / edge) if edge > 0 else None,
            "max_profit": None
            if max_cashout is None
            else max_cashout - deposit,
        },
        "closed_form": {
            "model": "turnover",
            "cashout": linear_cashout(structure, deposit, bonus, turnover, rtp, max_cashout),
            "ev": ev_closed,
            "ev_per_deposit": ev_closed / deposit,
        },
        "monte_carlo": None,
    }

    if trials > 0:
        report["monte_carlo"] = monte_carlo(
            structure=structure,
            deposit=deposit,
            bonus=bonus,
            turnover=turnover,
            rtp=rtp,
            trials=trials,
            seed=seed,
            bet=bet,
            payout=payout,
            max_cashout=max_cashout,
            target_multiple=target_multiple,
        )

    return _round_floats(report)


def _round_floats(obj, places: int = 6):
    """Strip binary float noise (100 - 160.00000000000003 -> -60.0) recursively."""
    if isinstance(obj, float):
        return round(obj, places)
    if isinstance(obj, dict):
        return {key: _round_floats(value, places) for key, value in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_round_floats(value, places) for value in obj]
    return obj


def _money(value: float) -> str:
    sign = "-" if value < 0 else ""
    return "%s$%s" % (sign, format(abs(value), ",.2f"))


def _signed(value: float) -> str:
    return ("+" if value >= 0 else "") + _money(value)


def format_report(report: Dict[str, object], width: int = 24) -> str:
    """Human-readable block. Aligned, no box drawing."""
    inputs = report["inputs"]  # type: ignore[index]
    derived = report["derived"]  # type: ignore[index]
    closed = report["closed_form"]  # type: ignore[index]
    mc = report["monte_carlo"]

    def row(label: str, value: str) -> str:
        return "  %-*s%s" % (width, label, value)

    lines: List[str] = []
    lines.append("bonus-ev-calculator %s" % report["version"])
    lines.append("structure: %s" % str(inputs["bonus_type"]).upper())  # type: ignore[index]
    lines.append("")

    lines.append("Inputs")
    lines.append(row("Deposit", _money(inputs["deposit"])))  # type: ignore[index]
    cap_note = " (capped)" if derived["bonus_cap_applied"] else ""  # type: ignore[index]
    lines.append(
        row(
            "Bonus",
            "%s  (%g%% match%s)"
            % (_money(derived["bonus"]), inputs["match_percent"], cap_note),  # type: ignore[index]
        )
    )
    basis_label = {
        "bonus": "bonus",
        "deposit": "deposit + bonus",
        "flat": "flat amount",
    }[str(inputs["basis"])]  # type: ignore[index]
    lines.append(
        row(
            "Turnover required",
            "%s  (%gx %s)" % (_money(derived["turnover"]), inputs["wagering"], basis_label),  # type: ignore[index]
        )
    )
    lines.append(row("RTP", "%.2f%%" % (100.0 * float(inputs["rtp"]))))  # type: ignore[index]
    lines.append(row("House edge", "%.2f%%" % (100.0 * float(derived["house_edge"]))))  # type: ignore[index]
    lines.append(row("Expected edge loss", _money(derived["house_edge_loss"])))  # type: ignore[index]
    if inputs["max_cashout"] is not None:  # type: ignore[index]
        lines.append(row("Max cashout", _money(inputs["max_cashout"])))  # type: ignore[index]
        lines.append(row("Max profit", _money(derived["max_profit"])))  # type: ignore[index]

    lines.append("")
    lines.append("Closed form (turnover model)")
    lines.append(row("Expected value", _signed(closed["ev"])))  # type: ignore[index]
    lines.append(row("EV per $1 deposited", _signed(closed["ev_per_deposit"])))  # type: ignore[index]
    if derived["breakeven_turnover"] is not None:  # type: ignore[index]
        lines.append(
            row(
                "Break-even turnover",
                "%s  (%.1fx)"
                % (_money(derived["breakeven_turnover"]), derived["breakeven_multiple"]),  # type: ignore[index]
            )
        )

    if mc:
        m = mc  # type: ignore[assignment]
        lines.append("")
        lines.append(
            "Monte Carlo (%s trials, seed %d)"
            % (format(m["trials"], ","), m["seed"])  # type: ignore[index]
        )
        lines.append(
            row(
                "Bet size",
                "%s  (%.0f rounds, %.2fx payout)"
                % (
                    _money(m["bet"]),  # type: ignore[index]
                    (derived["turnover"] / m["bet"]) if m["bet"] else 0.0,  # type: ignore[index]
                    m["payout"],  # type: ignore[index]
                ),
            )
        )
        lines.append(
            row(
                "Expected value",
                "%s  +/- %s (95%% CI)"
                % (_signed(m["ev"]), _money(m["ci95"])),  # type: ignore[index]
            )
        )
        lines.append(row("Median cashout", _money(m["median_cashout"])))  # type: ignore[index]
        lines.append(row("Profit probability", "%.1f%%" % (100.0 * m["profit_rate"])))  # type: ignore[index]
        lines.append(row("Completion rate", "%.1f%%" % (100.0 * m["completion_rate"])))  # type: ignore[index]
        lines.append(row("Bust rate", "%.1f%%" % (100.0 * m["bust_rate"])))  # type: ignore[index]
        if inputs["max_cashout"] is not None:  # type: ignore[index]
            lines.append(row("Cap impact", _signed(m["cap_impact"])))  # type: ignore[index]

    return "\n".join(lines)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Expected value of a casino deposit bonus: closed form plus seeded Monte Carlo.",
        epilog="Example: bonus_ev.py --deposit 100 --match 100 --wager 40 --rtp 96",
    )
    parser.add_argument("--deposit", type=float, required=True, help="amount you deposit")
    parser.add_argument("--match", type=float, default=100.0, help="bonus match in percent (default 100)")
    parser.add_argument("--bonus-cap", type=float, default=None, dest="bonus_cap", help="maximum bonus credited")
    parser.add_argument("--wager", type=float, default=40.0, help="wagering requirement multiplier (default 40)")
    parser.add_argument(
        "--basis",
        default="bonus",
        help="what the multiplier applies to: bonus (default), deposit (=deposit+bonus) or flat amount",
    )
    parser.add_argument("--rtp", type=float, default=96.0, help="game RTP, 96 or 0.96 (default 96)")
    parser.add_argument(
        "--bonus-type",
        default="cashable",
        dest="bonus_type",
        help="cashable (browser calculator model, default), sticky, or parachute (non-sticky)",
    )
    parser.add_argument("--max-cashout", type=float, default=None, dest="max_cashout", help="maximum you may withdraw")
    parser.add_argument("--trials", type=int, default=10000, help="Monte Carlo trials, 0 to skip (default 10000)")
    parser.add_argument("--seed", type=int, default=42, help="Monte Carlo seed (default 42)")
    parser.add_argument("--bet", type=float, default=None, help="stake per round (default: turnover/200)")
    parser.add_argument("--payout", type=float, default=2.0, help="payout per unit staked on a win (default 2.0)")
    parser.add_argument(
        "--target",
        type=float,
        default=2.0,
        dest="target_multiple",
        help="parachute only: withdraw at this multiple of the deposit (default 2.0)",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="emit JSON for agents and scripts")
    parser.add_argument("--version", action="version", version="bonus-ev-calculator " + __version__)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        report = analyse(
            deposit=args.deposit,
            match_percent=args.match,
            wagering=args.wager,
            basis=normalise_basis(args.basis),
            rtp=normalise_rtp(args.rtp),
            bonus_cap=args.bonus_cap,
            max_cashout=args.max_cashout,
            structure=normalise_structure(args.bonus_type),
            trials=args.trials,
            seed=args.seed,
            bet=args.bet,
            payout=args.payout,
            target_multiple=args.target_multiple,
        )
    except ValueError as exc:
        sys.stderr.write("error: %s\n" % exc)
        return 2

    if args.as_json:
        sys.stdout.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
    else:
        sys.stdout.write(format_report(report) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
