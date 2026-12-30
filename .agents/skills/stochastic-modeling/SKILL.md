---
name: stochastic-modeling
description: "Audit or improve LI4DER scenario generation, historical 8760 profiles, K-means day selection, probabilities, temporal aggregation, extremes, stochastic two-stage planning and chronological BESS operation. Use for representativeness, 5 vs 10 scenarios, annual dispatch, interday SOC, bootstrap, uncertainty, sensitivity and bias diagnostics. Do not silently replace original inputs or inflate the experiment grid."
---

# Stochastic modeling — LI4DER

## Entry and experimental design

- Read AGENTS.md and relevant CONTEXT.md/ROADMAP.md; inspect annual_inputs, profiles, scenarios and allocation/aggregation in live code/LI4DER.py. Read selected experimental_design, profile audit, historical day clusters, probabilities and representativeness; parse 8,760 records locally rather than pasting them into the conversation.
- Preserve one annual two-stage planning problem per Pmax/weight vector. Capacity shared, dispatch scenario-specific. Preserve independent four weights, final step 0.25, 625 combinations per Pmax, three Pmax sets (1,875 annual cases). Five representative days PER season means 20 days and 480 optimized hours, not 20 plans.
- Do not change number of scenarios, profiles, feature scaling, season definition, weights or storage boundary in the research model without agreement. Use diagnostics and new run IDs first.

## Data and probability checks

1. Audit each raw profile: hash, units, timestamp/time zone, ordering, count, duplicate/missing hours, leap/daylight-saving policy, minimum/maximum and energy totals. Require aligned 8,760 samples (365 × 24) for canonical annual input, solar night data consistent with its timestamp and plausible irradiance, wind [0,1] availability, demand nonnegative, price signed. Do not claim a historical coincidence if dates are unknown. Convert USD/MWh exactly once at correct boundary; preserve price spikes and negative prices.
2. Verify season membership and number of days (historical winter 90, spring/summer 92 each, autumn 91). Standardize features for clustering, not physical dispatch. Confirm day vectors jointly span load, PV, Wind and price with correct scaling, consistent within-day chronology and deterministic seed/init. Check that selected representatives are actual days nearest centers as implemented, not centroids described as measured medoids. Record cluster membership, representative dates, sizes and any reserved extreme day.
3. For each season s, selected day k with cluster count n_sk and D_s actual days: p(k|s)=n_sk/D_s; annual p(s,k)=n_sk/365. Sum conditional probabilities per season and annual probability to one (within stated numerical tolerance). Effective hours = sum 24*n_sk = 8,760, and annual weighted energy/revenue = sum n_sk*sum_h quantity*dt. Verify probabilities of extremal singleton days and no duplicates/double assignment. Do not multiply seasonal weights twice or normalize LI4DER weights as probabilities.
4. Compare full chronological year with weighted representatives by season and annual: demand energy/peak and ramps; solar/wind energy and capacity factors; mean and tail quantiles of prices, negative hours, daily spread, generation-price capture, covariance/correlation, renewable coincident peaks and critical electrical states. Compute error in original units and relative error when denominator valid. Report the historical Wind underrepresentation (about 13% in V2.4) as a reference to test, not a target to tune to. Geometric cluster metrics alone cannot validate investment economics.

## Select the least costly adequate representation

- Reproduce five-day/season reference, then compare ten-day with the same data and seeds, preserve-extremes on/off, and fifteen only when justified. Compare the full-year energy and price products, marginal investment/NPV, capacity/site choices, AC outcomes, solver times and memory. Define error budgets with the researcher before selection and do not claim universal thresholds. Keep seeds and memberships recorded; use alternate seeds only as labelled robustness.
- Preserve joint dependence; never independently pick a high PV day and a high price day to boost revenue. Avoid leakage between training and genuinely held-out validation; replaying the historic year from which representative days were selected is **full-year in-sample temporal validation**, not independent out-of-sample test. If other observed years exist, keep them independent and align sources.
- For the legacy synthetic fallback, document perturbation, correlation assumptions and sampling. The canonical 8,760 input bypasses sigma/raw-scenarios; do not claim uncertainty changed when those flags have no effect. Distinguish empirical day weights from probabilities of different future years.
- If daily cyclic SOC suppresses interday arbitrage, propose diagnostics in isolated BESS first, then fixed-capacity chronological dispatch for all 8,760 hours. Keep daily-reference baseline. Transfer end SOC to next window, use explicit initial/final boundary and optionally look-ahead/overlap with nonoverlapping committed accounting. Rolling horizon can be suboptimal; avoid fictitious initial stored energy or terminal dumping. For representative day state transitions use a validated occurrence-to-medoid mapping with chronology/intra/inter-period bounds; arbitrary concatenation or multiplying SOC transitions by cluster weight is invalid. Scenario linkage changes recourse separability; coordinate before proposing Benders.
- Estimate model size from current per-hour variables and rows; 8,760/480=18.25 is a state-count factor, not guaranteed runtime. Keep full dispatch evaluation distinct from full-resolution reoptimization of capacity. Perform chronological AC feasibility before claims about actual operating performance.

## Sensitivity and statistical inference

Use matched seeds/scenarios for one-weight-at-a-time comparisons; differences in optimal value are parametric sensitivities, not shadow prices. Preserve site-capacity fingerprints and measure saturation across allocation, dispatch, payment and impacts. Treat deterministic factorial grid points as designed cases, not independent random observations. Bootstrap only with a defensible sampling unit and dependence handling (paired scenarios or blocks for temporally correlated data), report resampling assumptions; no spurious significance from 625 grid points. Group correlated indicators only as approved in CONTEXT.md (orientation, Pearson and Spearman, threshold and majority; no redundancy inference from one case).

## Deliver

Produce a compact reproducibility table: source hashes, seed, selected days, probability sum, effective hours, feature scaling, metrics vs full year, solver time/AC feasibility, remaining bias and recommendation. Propose one change at a time with approval and new-run fingerprints.

## Technical references

- Kotzur, L. et al. (2018). Time series aggregation for energy system design: Modeling seasonal storage. Applied Energy 213, 123–135. [DOI 10.1016/j.apenergy.2018.01.023](https://doi.org/10.1016/j.apenergy.2018.01.023). Inter/intra-period state linkage and chronology.
- Kotzur, L. et al. (2018). Impact of different time series aggregation methods on optimal energy system design. Renewable Energy 117, 474–487. [DOI 10.1016/j.renene.2017.10.017](https://doi.org/10.1016/j.renene.2017.10.017). Aggregation quality and system-dependent choice.
- scikit-learn, [KMeans API](https://scikit-learn.org/stable/modules/generated/sklearn.cluster.KMeans.html): initialization, labels, convergence; use documentation matching the installed version.
- EIA, [Real-time Operating Grid](https://www.eia.gov/electricity/gridmonitor/): regional generation/demand data provenance. Not feeder-specific measurements or marginal emissions.
- CONTEXT.md sections 6–9: project-specific probabilities, input hashes and historic baseline; ROADMAP.md scenario and chronology work.
