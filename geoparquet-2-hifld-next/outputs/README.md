# Historical benchmark outputs

The CSVs, `summary.json` and `run.log` are the original clean-checkout benchmark from PR332. They have
not been rerun after the December 23 sampling correction. In every historical output, `water-lines-1`
means the **South Dakota partition** (`state_fips=46/part-000.parquet`), with 84,431 rows; it does not
mean all NFHL water lines. Measurements and aggregate byte totals remain measurements of those original
six files.

`catalog-count-check.json` is a separate December 23 check of all 56 published Parquet footers. It read
670,543 footer bytes and found 6,130,593 rows, matching the catalog. No benchmark timings, conversions
or national feature scan were rerun for that check.

Future notebook runs use the corrected single-file eligibility rule and may select different files.
