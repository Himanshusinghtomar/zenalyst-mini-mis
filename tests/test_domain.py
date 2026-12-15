import unittest
from datetime import date
from decimal import Decimal

from mini_mis.domain.dates import month_end, parse_date, reporting_months
from mini_mis.domain.errors import InputError
from mini_mis.domain.models import RecordKey, Source
from mini_mis.domain.money import cash_after_tds, format_money, parse_money


class MoneyTests(unittest.TestCase):
    def test_valid_grouping_and_exact_paise(self):
        for text in ("16,11,944.26", "1,611,944.26", "1611944.26"):
            with self.subTest(text=text):
                self.assertEqual(parse_money(text), 161194426)
        self.assertEqual(format_money(-10568666), "-105686.66")

    def test_malformed_values_are_not_silently_cleaned(self):
        for text in ("1,23,45.00", "NaN", "Infinity", "12.345", "1e4", "", "-1.00"):
            with self.subTest(text=text), self.assertRaises(InputError):
                parse_money(text)

    def test_tds_rounds_to_whole_rupees(self):
        self.assertEqual(cash_after_tds(138960700, 163973626, Decimal("0.02")), 161194426)
        self.assertEqual(cash_after_tds(19081434, 24424236, Decimal("0.001")), 24405136)
        self.assertEqual(cash_after_tds(105000, 120000, Decimal("0.01")), 118900)


class DateTests(unittest.TestCase):
    def test_source_formats_and_explicit_two_digit_year(self):
        for text, source in (
            ("04.07.2026", "sap"),
            ("4-Jul-26", "tally"),
            ("2026-07-04", "tally"),
            ("04/07/2026", "bank"),
        ):
            self.assertEqual(parse_date(text, source), date(2026, 7, 4))
        self.assertEqual(parse_date("1-Jan-99", "tally").year, 2099)

    def test_invalid_dates_and_months(self):
        with self.assertRaises(InputError):
            parse_date("31/02/2026", "bank")
        with self.assertRaises(InputError):
            month_end("2026-13")
        self.assertEqual(month_end("2028-02"), date(2028, 2, 29))
        self.assertEqual(
            reporting_months(date(2026, 12, 1), date(2027, 2, 1)), ("2026-12", "2027-01", "2027-02")
        )

    def test_identity_is_source_scoped(self):
        self.assertNotEqual(RecordKey(Source.SAP, "001"), RecordKey(Source.TALLY, "001"))


if __name__ == "__main__":
    unittest.main()
