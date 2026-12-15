import unittest
from datetime import date

from support import bank, dataset, invoice, voucher

from mini_mis.domain.errors import InvariantError
from mini_mis.domain.models import Link, MatchType
from mini_mis.normalize.resolver import PartyResolver, resolve_dataset
from mini_mis.reconcile.bank import match_bank
from mini_mis.reconcile.duplicates import find_duplicates
from mini_mis.reconcile.invoices import match_invoices
from mini_mis.reconcile.ledger import AllocationLedger
from mini_mis.reconcile.subsets import unique_subset


class ResolutionTests(unittest.TestCase):
    def test_reference_from_another_party_is_not_retained(self):
        resolver = PartyResolver(
            (invoice(), invoice("I2", party="C2", name="Beta Builders", reference="INV-102"))
        )
        result = resolver.resolve(voucher(narration="INV 102"))
        self.assertEqual(result.party_id, "C1")
        self.assertEqual(result.references, ())

    def test_tied_names_are_marked_ambiguous(self):
        resolver = PartyResolver(
            (invoice(name="Alpha Materials"), invoice("I2", party="C2", name="Alpha Consultants"))
        )
        result = resolver.resolve(voucher(name="Alpha", narration=""))
        self.assertIsNone(result.party_id)
        self.assertTrue(result.ambiguous)


class MatchingTests(unittest.TestCase):
    def test_one_voucher_can_settle_two_invoices(self):
        first, second = invoice(), invoice("I2", reference="INV-102")
        payment = voucher(amount=23200, narration="INV 101 INV 102")
        data = dataset((first, second), (payment,))
        ledger = AllocationLedger(data, {first.key: 11600, second.key: 11600})
        match_invoices(data, resolve_dataset(data), set(), ledger)
        self.assertEqual(len(ledger.links), 2)
        self.assertEqual(sum(link.right_cash_paise for link in ledger.links), 23200)

    def test_mistyped_existing_reference_does_not_override_unique_complete_cash(self):
        first, second = invoice(gross=23600, net=20000), invoice("I2", reference="INV-102")
        early = voucher(amount=23200, narration="INV 999")
        later = voucher("V2", amount=11600, narration="INV 101", day=date(2026, 7, 5))
        data = dataset((first, second), (early, later))
        ledger = AllocationLedger(data, {first.key: 23200, second.key: 11600})
        match_invoices(data, resolve_dataset(data), set(), ledger)
        self.assertEqual(
            {(edge.left, edge.right) for edge in ledger.links},
            {(first.key, early.key), (second.key, later.key)},
        )

    def test_two_vouchers_can_trace_to_one_bank_line(self):
        first, second = voucher(amount=5000), voucher("V2", amount=6600)
        line = bank()
        data = dataset((invoice(),), (first, second), (line,))
        ledger = AllocationLedger(data, {})
        match_bank(data, resolve_dataset(data), set(), ledger)
        self.assertEqual({link.left for link in ledger.links}, {first.key, second.key})
        self.assertEqual(sum(link.right_cash_paise for link in ledger.links), 11600)

    def test_one_voucher_can_trace_to_several_bank_lines(self):
        payment = voucher()
        first, second = bank(amount=5000), bank("B2", amount=6600)
        data = dataset((invoice(),), (payment,), (first, second))
        ledger = AllocationLedger(data, {})
        match_bank(data, resolve_dataset(data), set(), ledger)
        self.assertEqual(len(ledger.links), 2)
        self.assertEqual(ledger.remaining("bank", payment), 0)

    def test_ambiguous_bank_counterparts_are_not_consumed_in_a_later_pass(self):
        first, second, line = voucher(narration=""), voucher("V2", narration=""), bank()
        data = dataset((invoice(),), (first, second), (line,))
        ledger = AllocationLedger(data, {})
        exceptions = match_bank(data, resolve_dataset(data), set(), ledger)
        self.assertEqual(ledger.links, [])
        self.assertEqual({item.exception_type for item in exceptions}, {"needs_review"})

    def test_partial_equal_vouchers_are_not_business_duplicates(self):
        first, second = (
            voucher(amount=5800, narration="INV 101 part payment"),
            voucher("V2", amount=5800, narration="INV 101 part payment", row=2),
        )
        data = dataset((invoice(),), (first, second))
        duplicates, _ = find_duplicates(data, resolve_dataset(data))
        self.assertEqual(duplicates, set())

    def test_amount_mismatch_preserves_both_actual_allocations(self):
        payment, line = voucher(), bank(amount=11582)
        data = dataset((invoice(),), (payment,), (line,))
        ledger = AllocationLedger(data, {})
        exceptions = match_bank(data, resolve_dataset(data), set(), ledger)
        self.assertEqual(
            (ledger.links[0].left_cash_paise, ledger.links[0].right_cash_paise), (11600, 11582)
        )
        self.assertEqual(exceptions[0].key, payment.key)
        self.assertEqual(exceptions[0].exception_type, "amount_mismatch")

    def test_group_validation_is_atomic_on_capacity_failure(self):
        bill, payment = invoice(), voucher()
        data = dataset((bill,), (payment,))
        ledger = AllocationLedger(data, {bill.key: 11600})
        edge = Link(bill.key, payment.key, MatchType.EXACT, 1000000, 11601, 11601, "test", "test")
        with self.assertRaises(InvariantError):
            ledger.accept("invoice", [edge])
        self.assertEqual(ledger.links, [])
        self.assertEqual(ledger.remaining("invoice", bill), 11600)

    def test_subset_search_does_not_choose_between_two_solutions(self):
        self.assertIsNone(unique_subset([10, 20, 30], 30, lambda number: number))
        self.assertEqual(unique_subset([10, 21, 30], 31, lambda number: number), (10, 21))


if __name__ == "__main__":
    unittest.main()
