import json
import unittest
from datetime import date
from decimal import Decimal

from support import bank, dataset, invoice, voucher

from mini_mis.domain.models import Link, MatchType, Reconciliation
from mini_mis.reporting.dashboard import render_dashboard
from mini_mis.reporting.exports import match_rows
from mini_mis.reporting.json_codec import dumps
from mini_mis.reporting.monthly import project_month


class MonthlyTests(unittest.TestCase):
    def test_partial_cash_retains_full_gross_and_opening_invoice_is_not_revenue(self):
        bill, receipt = invoice(), voucher(amount=5800)
        edge = Link(bill.key, receipt.key, MatchType.EXACT, 1000000, 5800, 5800, "test", "partial")
        data = dataset((bill,), (receipt,))
        result = Reconciliation((edge,), (), {bill.key: 11600}, {})
        report = project_month(data, result, "2026-07")
        self.assertEqual(report.summary["receivables_outstanding"], Decimal("118.00"))
        self.assertEqual(report.summary["revenue"], 0)

    def test_future_voucher_link_exports_but_does_not_clear_month_end_bank(self):
        receipt, line = voucher(day=date(2026, 8, 1)), bank(day=date(2026, 7, 31))
        edge = Link(receipt.key, line.key, MatchType.EXACT, 1000000, 11600, 11600, "test", "timing")
        data = dataset((), (receipt,), (line,))
        result = Reconciliation((edge,), (), {}, {})
        july = project_month(data, result, "2026-07")
        self.assertEqual(july.summary["unreconciled_count"], 1)
        self.assertEqual(len(match_rows(data, result, {"2026-07"})), 1)
        self.assertEqual(july.exceptions[0].key, line.key)

    def test_empty_month_carries_last_bank_balance(self):
        line = bank(balance=11600)
        report = project_month(dataset(banks=(line,)), Reconciliation((), (), {}, {}), "2026-08")
        self.assertEqual(report.summary["closing_bank_balance"], Decimal("116.00"))
        self.assertEqual(report.summary["net_cash_flow"], 0)

    def test_money_json_uses_decimal_literals_and_roundtrips(self):
        text = dumps({"money": Decimal("100053528.96"), "count": 1})
        self.assertIn("100053528.96", text)
        self.assertEqual(json.loads(text, parse_float=Decimal)["money"], Decimal("100053528.96"))
        with self.assertRaises(TypeError):
            dumps(1.2)

    def test_dashboard_escapes_embedded_script_terminators(self):
        data = dataset(banks=(bank(),))
        report = project_month(data, Reconciliation((), (), {}, {}), "2026-07")
        html = render_dashboard(
            (report,), [{"reason": "</script><script>alert(1)</script>"}], "test"
        )
        self.assertNotIn("</script><script>alert(1)", html)
        self.assertIn("\\u003c/script>", html)


if __name__ == "__main__":
    unittest.main()
