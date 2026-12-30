# BC Hydro regional outage prediction: offline historical backtest
**Research only | Prepared December 30, 2026**

## Result
The lagged-observation models do not demonstrate operationally useful advance-warning skill. On significant regional outage days (≥1,000 customers simultaneously out at a sampled public feed observation), the 2024-selected models detected 590 of 831 positive region-days (71.0% recall), with 1,191 false-positive region-days (33.1% alert precision). On new threshold crossings, they detected 330 of 476 (69.3% recall) with 993 false positives (24.9% precision). The 24-change filter leaves 468 of 728 held-out calendar days; absolute performance reflects this selected sample, not all days. No live dashboard change, deployment, forecast service or scheduled job was made.

## Study design
- Chronological split: 2020-10-22 to 2023-12-31 training, 2024 tuning, 2025-01-01 to 2026-12-29 held out. Weather station selection was rebuilt using training-period observations, location and outage records only, with at least 90 weather measurement days and 20 observed training IDs within 30 km per station-region pair. The originally recovered public outage and ECCC daily weather files are the inputs.
- Prediction point: target-day midnight, fixed PST. Main weather features use daily observations dated two or more calendar days prior and 3/7-day lagged precipitation. Previous sampled outage activity is included in the persistence and combined models only if prior archive coverage is sufficient. Source archive has no publication timestamps for weather, so actual operational delivery time is not verified. No true historical issue-time weather forecast archive was obtained for this test.
- Baselines: season-only logistic regression and prior-outage persistence with season. Weather-only and combined models use logistic regression or shallow histogram gradient boosting (chosen by 2024 average precision, ties by Brier score), regional station medians/extreme percentiles and missingness. Freeze models and alert thresholds after 2024, without retraining on 2025–26. Best main family per region/task selected by validation average precision.
- Targets: significant day (sampled peak ≥1,000), new escalation (same threshold crossing only when prior qualifying day was below 1,000), major day (sampled peak ≥5,000). Threshold bands are research choices, not official operational triggers. Dates with fewer than 24 valid source changes excluded from main evaluation; rerun with ≥12 for sensitivity. A missing community/region row within a valid day means no observed active outage, not proof of no outage. Archive update frequency can be related to outage activity.
- Probability thresholds maximize F1 on 2024, balancing precision and recall. A secondary threshold limits 2024 alert volume to at most 15% of eligible station-region dates, and is then frozen. This is an exploratory alert budget, not an operational recommendation. A more recent one-day weather-observation proxy has unverified availability at the prediction point; realized same-day weather is a retrospective diagnostic with future information, never an eligible deployable model.
- Metrics: recall = correct alerts/positive days; precision = correct alerts/all alerts; average precision (AP) summarizes the precision–recall curve; macro AP weights each region equally; ROC AUC 0.5 indicates little ranking discrimination. Counts are region-days, not independent storms. No precise hours of lead time, customer-level forecasts, outage cause or restoration estimates are claimed.

## Main selected model results

### Significant outage days (≥1,000 customers)
| Region | Selected family | Test dates | Actual positives | Detected | False alarms | Missed | Recall | Precision | AP |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Lower Mainland | persistence | 468 | 265 | 263 | 202 | 2 | 99.2% | 56.6% | 0.637 |
| North VI | persistence | 468 | 127 | 89 | 194 | 38 | 70.1% | 31.4% | 0.376 |
| South VI | persistence | 468 | 130 | 79 | 167 | 51 | 60.8% | 32.1% | 0.375 |
| Central Interior | persistence | 468 | 52 | 30 | 158 | 22 | 57.7% | 16.0% | 0.204 |
| Northern | weather_2day | 468 | 86 | 42 | 190 | 44 | 48.8% | 18.1% | 0.193 |
| Okanagan/Kootenay | persistence | 468 | 89 | 37 | 104 | 52 | 41.6% | 26.2% | 0.247 |
| Thompson/Shuswap | seasonal | 468 | 82 | 50 | 176 | 32 | 61.0% | 22.1% | 0.246 |

**Total:** 590 detected, 1,191 false positives, 241 misses; recall 71.0%, alert precision 33.1%, macro AP 0.325.

### New escalation days (crossing ≥1,000)
| Region | Selected family | Test dates | Actual positives | Detected | False alarms | Missed | Recall | Precision | AP |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Lower Mainland | seasonal | 199 | 98 | 93 | 95 | 5 | 94.9% | 49.5% | 0.504 |
| North VI | seasonal | 335 | 75 | 67 | 226 | 8 | 89.3% | 22.9% | 0.251 |
| South VI | persistence | 332 | 82 | 74 | 227 | 8 | 90.2% | 24.6% | 0.235 |
| Central Interior | weather_2day | 408 | 39 | 9 | 110 | 30 | 23.1% | 7.6% | 0.088 |
| Northern | seasonal | 373 | 62 | 42 | 165 | 20 | 67.7% | 20.3% | 0.199 |
| Okanagan/Kootenay | seasonal | 370 | 62 | 17 | 54 | 45 | 27.4% | 23.9% | 0.209 |
| Thompson/Shuswap | weather_2day | 378 | 58 | 28 | 116 | 30 | 48.3% | 19.4% | 0.190 |

**Total:** 330 detected, 993 false positives, 146 misses; recall 69.3%, alert precision 24.9%, macro AP 0.240.

### Major days (≥5,000)
| Region | Selected family | Test dates | Actual positives | Detected | False alarms | Missed | Recall | Precision | AP |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Lower Mainland | combined_2day | 468 | 60 | 18 | 54 | 42 | 30.0% | 25.0% | 0.259 |
| North VI | persistence | 468 | 16 | 8 | 99 | 8 | 50.0% | 7.5% | 0.116 |
| South VI | persistence | 468 | 24 | 1 | 0 | 23 | 4.2% | 100.0% | 0.274 |
| Central Interior | seasonal | 468 | 6 | 0 | 12 | 6 | 0.0% | 0.0% | 0.013 |
| Northern | Not scored | — | — | — | — | — | — | — | — |
| Okanagan/Kootenay | combined_2day | 468 | 20 | 1 | 1 | 19 | 5.0% | 50.0% | 0.129 |
| Thompson/Shuswap | persistence | 468 | 7 | 0 | 3 | 7 | 0.0% | 0.0% | 0.032 |

**Total:** 28 detected, 169 false positives, 105 misses; recall 21.1%, alert precision 14.2%, macro AP 0.137.
Northern had no ≥5,000 qualifying days in the 2024 tune set, so no threshold was calibrated. Six such days were observed in the qualifying held-out Northern dates; do not treat these as true negatives or zero misses.

## Comparison and diagnostics
The following AP values are from separately fixed region-specific models and are not threshold-specific. AP reflects class prevalence, so comparisons are between model families for the same target and common test sample. The same-day diagnostic is **not** a valid prediction.
| Model family | Significant macro AP | New escalation macro AP | Major macro AP |
| --- | --- | --- | --- |
| selected | 0.325 | 0.240 | 0.137 |
| seasonal | 0.297 | 0.249 | 0.066 |
| persistence | 0.331 | 0.248 | 0.136 |
| weather_2day | 0.302 | 0.255 | 0.090 |
| combined_2day | 0.332 | 0.261 | 0.113 |
| combined_1day_proxy | 0.368 | 0.298 | 0.126 |
| realized_weather_diagnostic | 0.418 | 0.355 | 0.212 |

## Alert-budget test and coverage sensitivity
| Target | Variant | Detected | False alarms | Missed | Recall | Precision |
| --- | --- | --- | --- | --- | --- | --- |
| significant_day | Main ≥24 changes, F1 | 590 | 1191 | 241 | 71.0% | 33.1% |
| significant_day | Main ≥24 changes, alert budget | 136 | 268 | 695 | 16.4% | 33.7% |
| significant_day | Sensitivity ≥12 changes, F1 | 685 | 1286 | 301 | 69.5% | 34.8% |
| new_escalation | Main ≥24 changes, F1 | 330 | 993 | 146 | 69.3% | 24.9% |
| new_escalation | Main ≥24 changes, alert budget | 80 | 323 | 396 | 16.8% | 19.9% |
| new_escalation | Sensitivity ≥12 changes, F1 | 421 | 1529 | 150 | 73.7% | 21.6% |
| major_day | Main ≥24 changes, F1 | 28 | 169 | 105 | 21.1% | 14.2% |
| major_day | Main ≥24 changes, alert budget | 37 | 303 | 96 | 27.8% | 10.9% |
| major_day | Sensitivity ≥12 changes, F1 | 56 | 410 | 98 | 36.4% | 12.0% |

## Interpretation
- Persistence/seasonal baselines are difficult to beat. The more recent previous-day weather proxy improves macro AP, but availability of daily weather reports at midnight is unverified. The realized target-day weather diagnostic improves mean AP for new escalations from 0.240 to 0.355; this suggests weather timing is relevant, but the diagnostic uses future information and does not establish forecast skill.
- Alert-budget restrictions reduce alerts but miss most new escalations: only 80/476 (16.8%) detected with 323 false alarms. There is no compelling operational threshold yet. The 12-change sensitivity gives similar overall conclusions.
- Major event prediction is particularly weak; high raw accuracy can simply reflect rarity. The test excludes sparse archive days, does not normalize customer exposure, and cannot establish exact outage starts or restoration durations. Correlated region-days and storms make independent-sample confidence intervals inappropriate. The result should not drive emergency activation or operational decisions.

## Recommended next phase
Acquire actual weather forecasts archived with documented issue/valid times (e.g. Environment Canada or NOAA model archives depending on usable period/terms). Train using comparably issued forecasts, calibrate on separate time period, and test with entire storms held out at 6/12/24/48 hours ahead. Join hourly onset counts and region/asset exposure, wind gusts, rainfall, snow/freezing rain, lightning and wildfire. Consider rare-event metrics and explicit false-alert costs, and compare prospectively in private shadow mode before any operational deployment.

## Files
The analysis bundle contains the complete per-region/per-task metrics, held-out probability and alert records, training station catchments, the 12-change sensitivity results and Python source. Run with Python 3 and pandas, numpy, scikit-learn; `python backtest.py historical-data output 24` and `python backtest.py historical-data output12 12`. Data inputs from BC_Hydro_Outage_Weather_History_2020-2026.zip (gzip the CSV files or use original backfill files). Library research bundle and GitHub historical-weather-research branch are separate from production.
