# passive-loss-check

Check synthetic Form 8582 passive loss worksheets offline.

[![Checks](https://github.com/bde-labs/passive-loss-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/passive-loss-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen) ![License MIT](https://img.shields.io/badge/license-MIT-blue)

## Quickstart

Run with a local synthetic worksheet:

```sh
uvx --from git+https://github.com/bde-labs/passive-loss-check passive-loss-check samples/exact.json
pipx install git+https://github.com/bde-labs/passive-loss-check
passive-loss-check samples/exact.json
python3 -B -m passive_loss_check samples/exact.json
```

From a source checkout, the sample ends with:

```text
files: 1, errors: 0, warnings: 0
```

This is an engineering checker on **made-up** Form 8582 passive loss worksheets. It is not tax advice. It redoes the math of Form 8582 (2025 revision) Parts I to IX for each year of a worksheet, applies the filing-status limits of 26 U.S.C. 469(i), checks that carried-over losses match from one year to the next and handles dispositions under 469(g)(1), then flags any stated number that does not match. The rules are restated from the public statute, form and Publication 925; nothing is copied from other projects. Python 3 standard library only, no network, no files written.

## Use

    python3 -B -m passive_loss_check WORKSHEET_FILE [WORKSHEET_FILE ...]
    bash check

A worksheet is JSON with `years` (1 to 10 consecutive years, see `samples/`). Money is a decimal string with at most 2 decimals (`magi` and the stated lines 1d, 2d and 3 may be negative); a float literal, an unknown key or a bad value exits 2. Output is one line per finding, `<file> <year> <check-id> <severity>: <expected> vs <stated>`, then `files: N, errors: X, warnings: W`. Exit 0 with no `error`, 1 with at least one, 2 for bad input or usage. A stated value that is absent prints the computed one with `(not stated)`.

## Checks

- `lines`: Parts I to III. 1d = 1a - 1b - 1c and 2d likewise, line 3 = 1d + 2d. A line 3 that is not a loss means every loss is allowed. Otherwise line 4 = the smaller of the line 1d loss and the line 3 loss, line 6 = MAGI but not below 0, line 8 = 50 percent of (line 5 - line 6) up to the cap, line 9 = the smaller of lines 4 and 8, line 10 = 1a + 2a, line 11 = 9 + 10.
- `filing-status`: line 5 and the cap are 150,000 and 25,000, or 75,000 and 12,500 for married filing separately who lived apart all year. Married filing separately who lived together at any time skip Part II and line 9 is 0. A stated line 8 or 9 that fits the other pair is an `error`.
- `allocation`: Part VI shares line 9 across rental activities with an overall loss by loss ratio; Part VII shares line 3 loss less line 9 across all loss activities (a Part VI activity enters with its loss less its allowance); Part VIII is unallowed and allowed per activity; Part IX splits an activity's unallowed amount over its forms by loss ratio. `ratio_places` is a whole number from 2 to 8 or `exact`. Amounts round half up to the cent. A `warn` states the dollar residue when rounded ratios do not total exactly 1.
- `carryforward`: for consecutive years each activity's `prior_unallowed` must equal the prior year's unallowed amount; a gap or a missing activity is an `error`.
- `disposition`: an entire, fully taxable disposition to an unrelated party with an overall loss releases the activity's current and prior losses; it leaves the worksheet and must not appear in the next year. A related party sale keeps the losses suspended, and a stated release is an `error`. Anything else keeps the losses suspended.

## Open facts and the choices made here

The IRS does not say how many decimals the ratios use, so it is an input and the residue is reported. MAGI is an input; the self-employment tax add-back in the instructions is not computed. An activity has either net income or a net loss, not both. An activity with forms must have no prior unallowed loss. Out of scope: MAGI computation, real estate professional status, material and significant participation, Form 8582-CR credits, installment-sale release, at-risk and basis limits, excess business loss and state tax.


## Contributing

Report problems in [Issues](https://github.com/bde-labs/passive-loss-check/issues). Share ideas in [Discussions](https://github.com/bde-labs/passive-loss-check/discussions).
