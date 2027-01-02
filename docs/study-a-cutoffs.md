# Study A cut-offs

Set on 2 January 2027 with the code at the tag `study-a-freeze` (`47d8681`), and published before
any method was run on the final tables.

Each cut-off is the largest one that reports a problem in at most 5% of 2,000 clean calibration
tables of that size. [The test spec](study-a-test-spec.md) explains how they are chosen.

| Rows the methods see | Method | Cut-off | False alarms on calibration tables |
|---|---|---|---|
| 240 | Engine | 0.0125 | 4.95% |
| 240 | Separate tests | 0.0115 | 4.75% |
| 240 | Combined tests | 0.0085 | 5.00% |
| 240 | heteroTests | 0.0300 | 5.00% |
| 900 | Engine | 0.0120 | 4.95% |
| 900 | Separate tests | 0.0100 | 4.80% |
| 900 | Combined tests | 0.0115 | 4.85% |
| 900 | heteroTests | 0.0225 | 5.00% |

No method failed on any calibration table, and the shared rate stayed at 5%. The final run uses
[study-a-cutoffs.json](study-a-cutoffs.json). Before setting them, we checked that the calibration
tables still matched [the fingerprint](study-a-fingerprint.md).
