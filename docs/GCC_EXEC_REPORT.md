# MS Job Watcher · 16 December 2026

## Recovery status

**Alerts are running. Coverage is incomplete.** The [499-source audit](PRODUCTION_AUDIT.tsv)
uses the last reviewed full scan. Completed means no recorded failure or identified
coverage warning. It does not establish that a company has current vacancies.

| Production run | Time | Completed | Failed | New matches | Email / Telegram batches |
|---|---:|---:|---:|---:|---:|
| [Before recovery](https://github.com/adityadev44/ms-job-watcher/actions/runs/49723460839) | 3h 04m | 437 / 482 | 45 | 13 | 5 / 5 |
| [First 499](https://github.com/adityadev44/ms-job-watcher/actions/runs/49750460349) | 42m | 442 | 57 | 178 | 26 / 26 |
| [Second 499](https://github.com/adityadev44/ms-job-watcher/actions/runs/49757523860) | 31m | 415 | 84 | 12 | 4 / 4 |
| [Third 499](https://github.com/adityadev44/ms-job-watcher/actions/runs/49763133492) | 32m 47s | 460 | 39 | 10 | 7 / 7 |
| [Provider recovery](https://github.com/adityadev44/ms-job-watcher/actions/runs/49774689665) | 42m 47s | 466 | 33 | 18 | 7 / 7 |

### Production results for 15051a9

**420 of 499 sources had no recorded gaps**, up from 370. The run counted
60,456 listings. Of the 466 completed sources, 49 returned zero listings.
Zero results can overlap with coverage warnings.

| Previous state | No recorded gap | Partial | Failed |
|---|---:|---:|---:|
| 39 failed | 14 | 7 | 18 |
| 90 partial | 38 | 39 | 13 |
| 370 without recorded gaps | 368 | 0 | 2 |

All eleven replacement feeds returned listings without recorded gaps.
ServiceNow, Albertsons, Cyient and Octave also completed without warnings.
21 boards reconciled their full India inventory against the published total.
The scan took ten minutes longer than the comparison run. Provider limits
vary between runs, so a single recovery does not establish lasting availability.

- **27 rate limits** included 19 stops during description retrieval and
  eight during search. Arctera was newly throttled.
- **Five access denials** affected AB InBev GCC, Gramener, NatWest Group,
  Navi and Zomato. NatWest had completed previously. Bharti Airtel timed out.
- **46 partial sources** included eight incomplete searches and 41 with
  unreadable descriptions, with three in both groups. Across the entire scan
  188 of 210 description warnings cited HTTP 429. Failed sources can stop
  before logging individual unverified IDs. Check both logs and summary.
- Both alert senders reported seven successful batches. The watcher saved
  [state](https://github.com/adityadev44/ms-job-watcher/commit/837497d) and
  queued the next run. Inbox receipt was not verified.

The first three 499-company scans reported **200 new matches across 37 employer alerts**.
The senders reported success on both channels. The [email route check](https://github.com/adityadev44/ms-job-watcher/actions/runs/49747068067)
confirmed Shivangi's exact configured address and SMTP acceptance. Inbox receipt is unconfirmed.

### Coverage and next checks

- **499 configured pipelines**, 848 tests passed. Alight, BCG and Thermo Fisher
  added 440 India listings during the initial check. BCG produced four matches
  and Thermo Fisher 13 using temporary job history.
- **179 of 368 GCC Index firms covered** (48.6%). The [ledger](GCC_INDEX_COVERAGE.tsv)
  retains 43 follow-ups and 146 unverified firms. Screening a candidate website
  does not establish whether its owner hires relevant engineers.
- Prioritize sources with persistent public access failures. Verify any alternative
  board against the employer's own site. Preserve failed and partial outcomes
  until the source returns usable results.
- The [second check](https://github.com/adityadev44/ms-job-watcher/actions/runs/49748038482)
  and [third check](https://github.com/adityadev44/ms-job-watcher/actions/runs/49752009680)
  confirmed recovered boards. Maersk and Lonza remained throttled in production.

## Earlier expansion snapshot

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

## Earlier 474-company baseline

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
