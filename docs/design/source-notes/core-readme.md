# Zenalyst take-home: Mini MIS Dashboard, data pack

This pack has three months of data (1 July to 30 September 2026) for a fictional construction company, plus our answers for July so you can check your output format and your logic. Read it together with the assignment brief.

## Files

| File | What it is | ID column |
| --- | --- | --- |
| `sap_invoices.csv` | Sales and purchase invoices from SAP. It covers every invoice posted from July to September, plus invoices posted before July that were still open on 1 July. | `Document No` |
| `tally_vouchers.csv` | The company's bank book (its current account ledger), exported from Tally. | `Voucher No` |
| `bank_statement.csv` | The bank statement for the same current account. | `Txn ID` |
| `opening_balances.json` | Opening balance of the account in Tally and at the bank on 1 July 2026. The two agreed on 30 June. | - |
| `answer_key_july/` | The `matches.csv`, `exceptions.csv` and `mis_summary.json` we expect for July. | - |

## Things to know about the data

- **Tally amounts:** in `tally_vouchers.csv`, Debit is money coming into the bank and Credit is money going out. Amounts use Indian digit grouping (1,23,456.00).
- **Journal vouchers:** these are book entries that hit the bank account, such as bank charges or interest booked by the accounts team.
- **TDS:** customers deduct TDS when they pay the company's invoices, and the company deducts TDS when it pays vendors. Rates vary by type of party. Expect cash amounts to be a little lower than invoice gross amounts.
- **Dates:** each file uses its own date format, and the date of the same transaction can differ by a few days between Tally and the bank.

## Conventions used in the answer key

The July key shows these conventions in practice. Your October output is scored the same way.

**Matches**

- A match is a link between two records: `sap` to `tally`, or `tally` to `bank`. There are no direct SAP-to-bank links. We score the pairs, not their left/right order and not `match_id`.
- The July key contains every SAP-to-Tally link whose Tally voucher is dated in July, and every Tally-to-bank link where the voucher or the bank line is dated in July.
- A Journal voucher that books several bank lines (for example, a month's bank charges) is linked to each of those lines.

**Exceptions**

- Each record has at most one exception, of the most specific type.
- `amount_mismatch` is reported on the Tally voucher. `duplicate` is reported on the later copy.
- An SAP invoice that simply hasn't been paid yet is not an exception.

**MIS figures**

- An invoice is "fully received" or "fully paid" when its whole amount, net of TDS, is covered by Tally vouchers dated on or before month end. Until then, it counts at its full gross amount.
- `top_5_vendors` is a list of `{"vendor": <SAP vendor name>, "net_amount": <number>}`.
- `unreconciled_amount` is the sum of the absolute amounts of the unreconciled bank lines.

**Bank reconciliation (bonus)**

Start from the book balance and add or subtract each item to arrive at the bank balance.

## The hidden test

For scoring, your command gets a folder with the same files covering 1 July to 31 October 2026. We score your October output.
