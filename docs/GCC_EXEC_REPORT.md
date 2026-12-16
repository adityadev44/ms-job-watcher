# MS Job Watcher · 16 December 2026

| Scope | Result | Interpretation |
|---|---:|---|
| Watcher | 482 → **496** | 14 new employers |
| GCC Index | **176 / 368** | 47.8% mapped to an existing or newly added pipeline |
| Remaining | **192** | 44 follow-ups and 148 without a verified relevant source |
| Tests | **737 passed** | Includes registry, configuration and state consistency |

All 206 open firms received a screening pass. Some checks reached only a candidate
domain or an access error. The [ledger](GCC_INDEX_COVERAGE.tsv) records the evidence.
These firms remain eligible for further work.

## Production checks

[Previous eight](https://github.com/adityadev44/ms-job-watcher/actions/runs/49710487811)
returned 410 listings and 12 matches. ExxonMobil and IQ-EQ had two each,
Marriott had six and Mattel had two. Boston Scientific, Eaton, LiveRamp and
Octave returned listings with no matches.

[New batch](https://github.com/adityadev44/ms-job-watcher/actions/runs/49744787971)
completed listing, sample description and matching checks for **13 of 14**.
The run failed because Lonza returned HTTP 429 on both attempts.
Albertsons returned no description for T500-26788 and T500-25061, so the matcher
skipped both. The two batches used temporary history and sent no alerts.
Counts reflect separate snapshots and do not indicate new alerts.

| New source | Listings | Matches |
|---|---:|---:|
| Abercrombie & Fitch | 11 | 0 |
| Albertsons | 75 | 10 |
| Curriculum Associates | 11 | 0 |
| FedEx | 66 | 1 |
| Eli Lilly and Company (India) | 24 | 0 |
| DSV | 6 | 0 |
| Festo | 4 | 0 |
| GlobalFoundries | 58 | 0 |
| MANN+HUMMEL | 17 | 0 |
| Reckitt | 71 | 0 |
| SKF | 41 | 0 |
| Veolia | 63 | 0 |
| Pegasystems | 16 | 0 |
| Lonza Group | Rate limited | — |
| **Total** | **463** | **11** |

## Last completed full scan at review time

[Run 49698864195](https://github.com/adityadev44/ms-job-watcher/actions/runs/49698864195)
ran an earlier 474-company revision. **437 completed, 37 failed**.
The completed pipelines counted 61,380 listings before filtering, including
previously seen jobs. 49 pipelines returned zero listings. No new matches
triggered a job alert. The logs report three error notification emails.
The watcher saved its state and started another scan.

## Failure review

**11 forbidden responses and 11 rate limits** accounted for 22 of 37 failures.
Prioritize replacement sources for Vanguard and United Airlines (404) and
Virtusa and Xoriant (DNS). Recheck rate limits before changing parsers.
The separate local retry requested one page per failed source. Ten returned
jobs, two returned empty lists and 25 failed again. A successful local page
does not establish production recovery.

| Employer | Production symptom | Local retry |
|---|---|---:|
| AB InBev GCC | 403 | 15 rows |
| Affine Analytics | 403 | 0 rows |
| Bharti Airtel | 403 | Failed |
| Apex Group | 429 | 6 rows |
| Arctera | 429 | Failed |
| Dover | 429 | Failed |
| Gramener | 403 | 20 rows |
| HCA Healthcare India | 403 | 20 rows |
| ICICI Bank | Unexpected response | Failed |
| Indegene | 400 | Failed |
| JLL | 400 | Failed |
| LatentView Analytics | 403 | 20 rows |
| Maersk | 429 | Failed |
| Mercedes-Benz Research and Development India | 500 | Failed |
| Murex | 429 | Failed |
| Navi | 403 | 20 rows |
| Perfios | 422 | 3 rows |
| Persistent Systems | 503 | Failed |
| Porter | 403 | 20 rows |
| Prudential | 429 / limit | Failed |
| Rapid7 | 429 | Failed |
| Sapiens International | 403 | Failed |
| SAP Labs | 429 | 0 rows |
| Sonata Software | Browser request | Failed |
| S&P Global | 429 | Failed |
| Swiggy | 402 | Failed |
| TCS | Unexpected response | Failed |
| Tiger Analytics | Unexpected response | Failed |
| Toyota Connected India | Browser request | 1 row |
| United Airlines | 404 | Failed |
| Vanguard | 404 | Failed |
| Vedanta | 403 | Failed |
| Virtusa | DNS | Failed |
| Wolters Kluwer | 429 / limit | 10 rows |
| Xoriant | DNS | Failed |
| Zendesk | 429 | Failed |
| Zomato | 403 | Failed |
