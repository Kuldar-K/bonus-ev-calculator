#!/usr/bin/env python3
"""Unit tests for bonus_ev.py.

Run with:  python3 -m unittest discover -s tests -v
       or: python3 -m unittest tests.test_bonus_ev -v

The Monte Carlo tests are seeded, so they are deterministic. Where a result has
a closed-form analytic value (a fair game's expected value, gambler's ruin, a
single round) the test asserts that identity rather than a hard-coded number.
"""

import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout, redirect_stderr

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bonus_ev  # noqa: E402


class TestNormalisation(unittest.TestCase):
    def test_structure_canonical_names(self):
        for name in ("cashable", "sticky", "parachute"):
            self.assertEqual(bonus_ev.normalise_structure(name), name)

    def test_structure_aliases(self):
        self.assertEqual(bonus_ev.normalise_structure("Non-Sticky"), "parachute")
        self.assertEqual(bonus_ev.normalise_structure("non_sticky"), "parachute")
        self.assertEqual(bonus_ev.normalise_structure("Phantom"), "sticky")
        self.assertEqual(bonus_ev.normalise_structure("second-chance"), "parachute")
        self.assertEqual(bonus_ev.normalise_structure("CASHABLE"), "cashable")

    def test_structure_rejects_unknown(self):
        with self.assertRaises(ValueError):
            bonus_ev.normalise_structure("welcome")

    def test_basis_aliases(self):
        self.assertEqual(bonus_ev.normalise_basis("x"), "bonus")
        self.assertEqual(bonus_ev.normalise_basis("BONUS"), "bonus")
        self.assertEqual(bonus_ev.normalise_basis("total"), "deposit")
        self.assertEqual(bonus_ev.normalise_basis("deposit+bonus"), "deposit")
        self.assertEqual(bonus_ev.normalise_basis("amount"), "flat")

    def test_basis_rejects_unknown(self):
        with self.assertRaises(ValueError):
            bonus_ev.normalise_basis("turnover")

    def test_rtp_accepts_percent_and_fraction(self):
        self.assertAlmostEqual(bonus_ev.normalise_rtp(96), 0.96)
        self.assertAlmostEqual(bonus_ev.normalise_rtp(0.96), 0.96)
        self.assertAlmostEqual(bonus_ev.normalise_rtp(99.5), 0.995)
        self.assertAlmostEqual(bonus_ev.normalise_rtp(1), 1.0)


class TestBonusAmount(unittest.TestCase):
    def test_plain_match(self):
        self.assertAlmostEqual(bonus_ev.bonus_amount(100, 100, None), 100.0)
        self.assertAlmostEqual(bonus_ev.bonus_amount(100, 150, None), 150.0)
        self.assertAlmostEqual(bonus_ev.bonus_amount(50, 225, None), 112.5)

    def test_cap_binds(self):
        self.assertAlmostEqual(bonus_ev.bonus_amount(1000, 100, 500), 500.0)

    def test_cap_does_not_bind(self):
        self.assertAlmostEqual(bonus_ev.bonus_amount(100, 100, 500), 100.0)

    def test_zero_match_is_free_bonus_of_nothing(self):
        self.assertAlmostEqual(bonus_ev.bonus_amount(100, 0, None), 0.0)


class TestTurnover(unittest.TestCase):
    def test_bonus_basis(self):
        self.assertAlmostEqual(bonus_ev.required_turnover(100, 100, 40, "bonus"), 4000.0)

    def test_deposit_basis(self):
        self.assertAlmostEqual(bonus_ev.required_turnover(100, 100, 40, "deposit"), 8000.0)

    def test_flat_basis(self):
        self.assertAlmostEqual(bonus_ev.required_turnover(100, 100, 2500, "flat"), 2500.0)

    def test_flat_basis_ignores_deposit_and_bonus(self):
        self.assertAlmostEqual(bonus_ev.required_turnover(999, 999, 10, "flat"), 10.0)

    def test_zero_wagering(self):
        self.assertAlmostEqual(bonus_ev.required_turnover(100, 100, 0, "bonus"), 0.0)


class TestBrowserParity(unittest.TestCase):
    """The browser calculator at /tools/bonus-ev-calculator/ computes
    EV = bonus - turnover * (1 - RTP). These are its own worked examples."""

    def test_default_page_example(self):
        # deposit 100, 100% match, 40x bonus, 96% RTP -> -$60.00
        ev = bonus_ev.linear_ev("cashable", 100.0, 100.0, 4000.0, 0.96)
        self.assertAlmostEqual(ev, -60.0)
        self.assertAlmostEqual(bonus_ev.linear_cashout("cashable", 100.0, 100.0, 4000.0, 0.96), 40.0)

    def test_example_200_deposit_100_percent(self):
        # 200 deposit, 100% -> 200 bonus, 40x -> 8000 turnover, 96% -> -120
        bonus = bonus_ev.bonus_amount(200, 100, None)
        turnover = bonus_ev.required_turnover(200, bonus, 40, "bonus")
        ev = bonus_ev.linear_ev("cashable", 200.0, bonus, turnover, 0.96)
        self.assertAlmostEqual(ev, -120.0)

    def test_blackjack_99_percent_at_40x(self):
        ev = bonus_ev.linear_ev("cashable", 100.0, 100.0, 4000.0, 0.99)
        self.assertAlmostEqual(ev, 60.0)

    def test_deposit_plus_bonus_basis(self):
        # (100 + 100) * 40 = 8000 turnover at 96% -> loss 320, EV -220
        ev = bonus_ev.linear_ev("cashable", 100.0, 100.0, 8000.0, 0.96)
        self.assertAlmostEqual(ev, -220.0)

    def test_capped_bonus_shrinks_turnover(self):
        # 500 deposit at 225% would be 1125, capped at 1000 -> turnover 40000
        bonus = bonus_ev.bonus_amount(500, 225, 1000)
        self.assertAlmostEqual(bonus, 1000.0)
        self.assertAlmostEqual(bonus_ev.required_turnover(500, bonus, 40, "bonus"), 40000.0)

    def test_zero_rtp_edge_is_exactly_the_bonus(self):
        ev = bonus_ev.linear_ev("cashable", 100.0, 100.0, 4000.0, 1.0)
        self.assertAlmostEqual(ev, 100.0)

    def test_breakeven_multiple_is_one_over_edge(self):
        # The page states: max profitable wagering < 1 / (1 - RTP)
        self.assertAlmostEqual(1.0 / (1.0 - 0.96), 25.0)
        self.assertAlmostEqual(1.0 / (1.0 - 0.99), 100.0)


class TestStructures(unittest.TestCase):
    def test_sticky_strips_the_bonus(self):
        # 100 + 100, 4000 turnover at 96% -> balance 40, bonus 100 stripped -> 0
        cashout = bonus_ev.linear_cashout("sticky", 100.0, 100.0, 4000.0, 0.96)
        self.assertAlmostEqual(cashout, 0.0)
        self.assertAlmostEqual(bonus_ev.linear_ev("sticky", 100.0, 100.0, 4000.0, 0.96), -100.0)

    def test_sticky_loss_is_capped_at_the_deposit(self):
        # Absurd turnover cannot lose more than the deposit in this model.
        ev = bonus_ev.linear_ev("sticky", 100.0, 100.0, 1000000.0, 0.96)
        self.assertAlmostEqual(ev, -100.0)

    def test_sticky_beats_nothing_when_turnover_is_cheap(self):
        # 10x bonus at 99% -> loss 10, so 90 of a 100 bonus survives stripping.
        cashout = bonus_ev.linear_cashout("sticky", 100.0, 100.0, 1000.0, 0.99)
        self.assertAlmostEqual(cashout, 90.0)
        self.assertAlmostEqual(bonus_ev.linear_ev("sticky", 100.0, 100.0, 1000.0, 0.99), -10.0)

    def test_cashable_beats_sticky(self):
        cashable = bonus_ev.linear_ev("cashable", 100.0, 100.0, 4000.0, 0.96)
        sticky = bonus_ev.linear_ev("sticky", 100.0, 100.0, 4000.0, 0.96)
        self.assertGreater(cashable, sticky)

    def test_parachute_falls_back_to_the_bonus_when_cash_is_wiped(self):
        # Deposit 100, 300% bonus = 300. 3750 turnover at 96% -> 150 edge.
        # Cash phase ends at -50, so the bonus phase runs: 300 - 150 = 150.
        cashout = bonus_ev.linear_cashout("parachute", 100.0, 300.0, 3750.0, 0.96)
        self.assertAlmostEqual(cashout, 150.0)
        self.assertAlmostEqual(bonus_ev.linear_ev("parachute", 100.0, 300.0, 3750.0, 0.96), 50.0)

    def test_parachute_keeps_the_cash_when_it_survives(self):
        # 10x bonus of 100 at 99% -> 10 edge; cash phase survives with 90.
        cashout = bonus_ev.linear_cashout("parachute", 100.0, 100.0, 1000.0, 0.99)
        self.assertAlmostEqual(cashout, 90.0)

    def test_parachute_never_returns_more_than_cashable(self):
        # The cashable model is deliberately unfloored (it mirrors the browser
        # calculator), so compare against a cashable cashout floored at zero.
        for turnover in (500.0, 1000.0, 4000.0, 20000.0):
            cashable = bonus_ev.linear_cashout("cashable", 100.0, 100.0, turnover, 0.96)
            parachute = bonus_ev.linear_cashout("parachute", 100.0, 100.0, turnover, 0.96)
            self.assertLessEqual(parachute, max(0.0, cashable) + 1e-9)


class TestMaxCashout(unittest.TestCase):
    def test_cap_truncates_cashable_upside(self):
        uncapped = bonus_ev.linear_ev("cashable", 100.0, 100.0, 1000.0, 0.96)
        capped = bonus_ev.linear_ev("cashable", 100.0, 100.0, 1000.0, 0.96, max_cashout=80.0)
        self.assertAlmostEqual(uncapped, 60.0)
        self.assertAlmostEqual(capped, -20.0)

    def test_cap_above_the_balance_changes_nothing(self):
        uncapped = bonus_ev.linear_ev("cashable", 100.0, 100.0, 1000.0, 0.96)
        capped = bonus_ev.linear_ev("cashable", 100.0, 100.0, 1000.0, 0.96, max_cashout=10000.0)
        self.assertAlmostEqual(uncapped, capped)

    def test_zero_cap_is_treated_as_unset(self):
        # The browser calculator treats a blank/zero bonus cap as "no cap"; the
        # withdrawable cap follows the same convention.
        ev = bonus_ev.linear_ev("cashable", 100.0, 100.0, 4000.0, 0.96, max_cashout=0.0)
        self.assertAlmostEqual(ev, -60.0)

    def test_sticky_respects_the_cap(self):
        cashout = bonus_ev.linear_cashout("sticky", 100.0, 100.0, 1000.0, 0.99, max_cashout=50.0)
        self.assertAlmostEqual(cashout, 50.0)


class TestMonteCarloDeterminism(unittest.TestCase):
    def test_same_seed_same_result(self):
        first = bonus_ev.monte_carlo("cashable", 100.0, 100.0, 500.0, 0.96, 500, 7, 5.0)
        second = bonus_ev.monte_carlo("cashable", 100.0, 100.0, 500.0, 0.96, 500, 7, 5.0)
        self.assertEqual(first, second)

    def test_different_seed_different_result(self):
        first = bonus_ev.monte_carlo("cashable", 100.0, 100.0, 500.0, 0.96, 500, 7, 5.0)
        second = bonus_ev.monte_carlo("cashable", 100.0, 100.0, 500.0, 0.96, 500, 8, 5.0)
        self.assertNotEqual(first["ev"], second["ev"])

    def test_rejects_bad_trials(self):
        with self.assertRaises(ValueError):
            bonus_ev.monte_carlo("cashable", 100.0, 100.0, 500.0, 0.96, 0, 1, 5.0)

    def test_rejects_payout_at_or_below_one(self):
        with self.assertRaises(ValueError):
            bonus_ev.monte_carlo("cashable", 100.0, 100.0, 500.0, 0.96, 100, 1, 5.0, payout=1.0)


class TestMonteCarloAnalyticIdentities(unittest.TestCase):
    def test_single_round_matches_the_closed_form(self):
        # One round of 1.00 at 96% RTP: EV must be bonus - 0.04 exactly in expectation.
        result = bonus_ev.monte_carlo(
            "cashable", 100.0, 100.0, 1.0, 0.96, 20000, 11, bet=1.0
        )
        self.assertAlmostEqual(result["ev"], 99.96, delta=0.1)

    def test_zero_edge_is_a_martingale(self):
        # With RTP = 1 the balance is a martingale and ruin absorbs at zero, so
        # expected cashout equals the starting playable balance: EV == bonus.
        result = bonus_ev.monte_carlo(
            "cashable", 100.0, 100.0, 400.0, 1.0, 8000, 3, bet=1.0
        )
        self.assertAlmostEqual(result["ev"], 100.0, delta=4.0 * result["ci95"] + 1.0)

    def test_zero_edge_sticky_never_loses_money(self):
        # Cashout is max(0, X - bonus) with E[X] == deposit + bonus, so by
        # convexity EV >= 0. This is a hard inequality, not a tolerance.
        result = bonus_ev.monte_carlo(
            "sticky", 100.0, 100.0, 400.0, 1.0, 4000, 5, bet=1.0
        )
        self.assertGreaterEqual(result["ev"], -1.0)

    def test_ruin_truncates_the_closed_form_loss(self):
        # A 40x bonus cannot lose more than the deposit, so the simulated EV sits
        # above the linear model's -60 but below the 0 that no play would give.
        closed = bonus_ev.linear_ev("cashable", 100.0, 100.0, 4000.0, 0.96)
        result = bonus_ev.monte_carlo(
            "cashable", 100.0, 100.0, 4000.0, 0.96, 500, 9, bet=2.0
        )
        self.assertAlmostEqual(closed, -60.0)
        self.assertGreater(result["ev"], closed)
        self.assertLess(result["ev"], 100.0)

    def test_rates_are_probabilities(self):
        result = bonus_ev.monte_carlo("cashable", 100.0, 100.0, 500.0, 0.96, 400, 2, 5.0)
        for key in ("profit_rate", "completion_rate", "bust_rate"):
            self.assertGreaterEqual(result[key], 0.0)
            self.assertLessEqual(result[key], 1.0)
        self.assertEqual(result["trials"], 400)
        self.assertEqual(result["seed"], 2)

    def test_higher_edge_lowers_ev(self):
        low = bonus_ev.monte_carlo("cashable", 100.0, 100.0, 1000.0, 0.99, 800, 4, 5.0)
        high = bonus_ev.monte_carlo("cashable", 100.0, 100.0, 1000.0, 0.90, 800, 4, 5.0)
        self.assertGreater(low["ev"], high["ev"])

    def test_cap_can_only_cost_money(self):
        result = bonus_ev.monte_carlo(
            "cashable", 100.0, 100.0, 1000.0, 0.99, 800, 6, 5.0, max_cashout=150.0
        )
        self.assertLessEqual(result["cap_impact"], 0.0)

    def test_cap_binds_more_when_it_is_tighter(self):
        loose = bonus_ev.monte_carlo(
            "cashable", 100.0, 100.0, 1000.0, 0.99, 800, 6, 5.0, max_cashout=1000.0
        )
        tight = bonus_ev.monte_carlo(
            "cashable", 100.0, 100.0, 1000.0, 0.99, 800, 6, 5.0, max_cashout=120.0
        )
        # A tighter cap costs more, so its impact is more negative.
        self.assertLessEqual(tight["cap_impact"], loose["cap_impact"])

    def test_higher_payout_raises_volatility(self):
        # Same RTP, but the win probability drops as the payout rises.
        low = bonus_ev.monte_carlo("cashable", 100.0, 100.0, 500.0, 0.96, 200, 1, 5.0, payout=2.0)
        high = bonus_ev.monte_carlo("cashable", 100.0, 100.0, 500.0, 0.96, 200, 1, 5.0, payout=10.0)
        self.assertGreater(low["win_probability"], high["win_probability"])
        self.assertAlmostEqual(low["win_probability"] * 2.0, high["win_probability"] * 10.0)


class TestAnalyseValidation(unittest.TestCase):
    def test_rejects_non_positive_deposit(self):
        with self.assertRaises(ValueError):
            bonus_ev.analyse(deposit=0)

    def test_rejects_negative_wagering(self):
        with self.assertRaises(ValueError):
            bonus_ev.analyse(deposit=100, wagering=-1)

    def test_rejects_impossible_rtp(self):
        with self.assertRaises(ValueError):
            bonus_ev.analyse(deposit=100, rtp=0)
        with self.assertRaises(ValueError):
            bonus_ev.analyse(deposit=100, rtp=1.5)

    def test_rejects_negative_caps(self):
        with self.assertRaises(ValueError):
            bonus_ev.analyse(deposit=100, bonus_cap=-5)
        with self.assertRaises(ValueError):
            bonus_ev.analyse(deposit=100, max_cashout=-5)

    def test_report_shape(self):
        report = bonus_ev.analyse(deposit=100, trials=100)
        for key in ("version", "inputs", "derived", "closed_form", "monte_carlo"):
            self.assertIn(key, report)
        self.assertEqual(report["inputs"]["bonus_type"], "cashable")
        self.assertEqual(report["closed_form"]["model"], "turnover")

    def test_trials_zero_skips_the_simulation(self):
        report = bonus_ev.analyse(deposit=100, trials=0)
        self.assertIsNone(report["monte_carlo"])
        self.assertAlmostEqual(report["closed_form"]["ev"], -60.0)

    def test_default_bet_is_turnover_over_2000(self):
        report = bonus_ev.analyse(deposit=100, trials=10)
        self.assertAlmostEqual(report["monte_carlo"]["bet"], 2.0)

    def test_cap_flag_is_reported_honestly(self):
        capped = bonus_ev.analyse(deposit=1000, match_percent=100, bonus_cap=500, trials=0)
        self.assertTrue(capped["derived"]["bonus_cap_applied"])
        uncapped = bonus_ev.analyse(deposit=100, match_percent=100, bonus_cap=500, trials=0)
        self.assertFalse(uncapped["derived"]["bonus_cap_applied"])

    def test_breakeven_values(self):
        report = bonus_ev.analyse(deposit=100, trials=0)
        self.assertAlmostEqual(report["derived"]["breakeven_turnover"], 2500.0)
        self.assertAlmostEqual(report["derived"]["breakeven_multiple"], 25.0)


class TestFormatting(unittest.TestCase):
    def test_report_contains_the_headline_numbers(self):
        report = bonus_ev.analyse(deposit=100, trials=0)
        text = bonus_ev.format_report(report)
        self.assertIn("-$60.00", text)
        self.assertIn("$4,000.00", text)
        self.assertIn("$160.00", text)
        self.assertIn("CASHABLE", text)

    def test_money_formats_thousands_and_negatives(self):
        self.assertEqual(bonus_ev._money(1234.5), "$1,234.50")
        self.assertEqual(bonus_ev._money(-1234.5), "-$1,234.50")
        self.assertEqual(bonus_ev._money(0), "$0.00")

    def test_signed_prefix(self):
        self.assertEqual(bonus_ev._signed(5), "+$5.00")
        self.assertEqual(bonus_ev._signed(-5), "-$5.00")


class TestCli(unittest.TestCase):
    def _run(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = bonus_ev.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_json_flag_emits_parseable_json(self):
        code, out, _ = self._run(["--deposit", "100", "--trials", "100", "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertAlmostEqual(payload["closed_form"]["ev"], -60.0)
        self.assertEqual(payload["inputs"]["bonus_type"], "cashable")

    def test_human_output_by_default(self):
        code, out, _ = self._run(["--deposit", "100", "--trials", "10"])
        self.assertEqual(code, 0)
        self.assertIn("Closed form", out)
        with self.assertRaises(json.JSONDecodeError):
            json.loads(out)

    def test_bad_input_exits_two(self):
        code, _, err = self._run(["--deposit", "0"])
        self.assertEqual(code, 2)
        self.assertIn("deposit", err)

    def test_unknown_bonus_type_exits_two(self):
        code, _, err = self._run(["--deposit", "100", "--bonus-type", "nope"])
        self.assertEqual(code, 2)
        self.assertIn("bonus type", err)

    def test_sticky_json_roundtrip(self):
        code, out, _ = self._run(
            ["--deposit", "100", "--wager", "40", "--bonus-type", "sticky", "--trials", "50", "--json"]
        )
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertAlmostEqual(payload["closed_form"]["ev"], -100.0)
        self.assertEqual(payload["inputs"]["bonus_type"], "sticky")


if __name__ == "__main__":
    unittest.main(verbosity=2)
