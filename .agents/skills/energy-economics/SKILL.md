---
name: energy-economics
description: "Analyze techno-economic feasibility of PV, Wind and BESS in LI4DER. Use for NPV, WACC, CAPEX, O&M, replacement, depreciation, terminal value, IRR, LCOE, LCOS, price capture, arbitrage, subsidies, incentives, windfall, market-price research or zero-investment economic diagnosis. Do not change research assumptions just to produce positive investments."
---

# Energy economics — LI4DER

## Entry and guardrails

- Read AGENTS.md and relevant CONTEXT.md sections 7–9 and ROADMAP.md. Treat live code/LI4DER.py and the selected run's experimental_design and financial parameters as authoritative. Historical numbers are benchmarks, not defaults to overwrite.
- Audit on a read-only basis first. Distinguish data, model assumptions, verified results, estimates and proposals. Ask approval before changing financial assumptions, tariff, eligibility, cost inputs or market participation.
- Keep investor CAPEX/O&M private, ordinary market revenue separate and LI4DER public incentive hypothetical. Never force technology adoption through invented revenue, cost reductions, subsidies or minimum capacity.

## Cash-flow and pricing audit

1. Rebuild transparent annual private cash flows: initial capex at t=0; physical replacements at relevant lives; residual at end; straight-line depreciation tax shield under the stated tax treatment; O&M and after-tax operating cash. Match model timing and discount real cash at real WACC, all in the same real monetary base. Check replacements, depreciation base resets, disposal, reserve and salvage tax assumptions. Preserve historical 25-year horizon, 3.97% real WACC and 25.7% tax until an evidenced change is approved. These are proxies, not definitive Iowa tax or cost of equity.
2. Compute NPV independently from cash-flow ledger, not from a cached scalar. Reconcile scheduled and measured AC NPV and VP gross public payments vs after-tax investor proceeds. For an equivalent annual cost use the same discounting, taxes and residual as NPV. Avoid comparing upfront thousands of dollars directly to one-hour revenue. Compute IRR only if meaningful/unique; LCOE on consistent energy/cost basis, LCOS distinguish charge cost from equipment cost. No zero denominator converted to zero.
3. Audit each cost source for equipment scale, installation fixed vs variable, power kW versus energy kWh, AC/DC, price year, O&M scope, augmentation/degradation and lifetime. Do not transplant utility-scale Wind/BESS CAPEX to a small distribution site. The V2.4 linear fixed-cost allocation and LFP assumption are proxies; record limitations. Do not count a full replacement and augmentation twice for the same service without justification. Preserve original cost and price in regression tests.
4. Price research: distinguish retail tariff, wholesale DA/RT LMP and a contractually remunerable DER export; MISO prices or average retail tariff do not establish eligibility. Record node/hub, time zone, timestamp convention, year, source URL, currency, units, access date, missing/negative treatment, title/page and transformation. Preserve 8,760 aligned hours and retain the prior CSV. Do not label the historical load-linked synthetic price as observed nodal LMP. No automatic fallback to synthetic prices in published results.

## LI4DER revenue and zero investment

Current approved policy (confirm live code): hourly net DER injection = PV + Wind + discharge - charge. Market cash = signed price in USD/kWh × net injection × dt. BESS buys and sells at modeled full price (hypothesis of symmetry); negative prices must retain their sign. Eligible renewable energy = min(gross renewable generation, positive net injection) × dt; bonus per factor = 0.30/4 × independent weight × positive price × eligibility × eligible energy. Weights [0,1] are independent; four 0.25 weights imply ceiling 7.5%, four 1 imply ceiling 30%. Do not pay grid-charged BESS energy as renewable simply because it is later discharged.

- Compare Wind/PV historical and representative availability (kWh/kW-year), capacity factor, price captured (sum pE / sum E), market receipts, upper bonus, equivalent cost and break-even price. Include curtailment where relevant; negative-price curtailment changes the bound. Historical V2.4 Wind data indicated negative margin even with full bonus; verify in current run rather than force new costs.
- For BESS solve small 1 kW LP dispatch tests at 1/2/4/8h with identical approved costs, 95% charge and discharge (round-trip 90.25%), SOC 10–90%, no simultaneous charge/discharge. Report charge purchase cost, discharge sales, losses, cycles, arbitrage margin before/after cost, NPV. Compare daily-cyclic with chronological interday test and a documented terminal SOC; do not compare revenue from free starting energy. A relaxed upper bound may be optimistic; if positive price spread exists, verify it covers costs, not merely gross trade. One-cycle break-even before fixed/degradation cost: selling price greater than buying price divided by round-trip efficiency for positive purchase price; solve full dispatch for negative prices and real constraints.
- Compare relaxed isolated, fixed hybrid, and fully optimized cases. Margins alone do not prove global non-investment under joint network benefits. Check economic screening with mathematical-optimization. A constrained fixed-plan test demonstrates accounting, not optimality.
- For potential capacity/flexibility/grid service revenue, define physical quantity, unit, counterfactual, delivered service, scarcity/availability, tariff/contract evidence and budget. Do not reclassify energy arbitrage as a second payment for the same service; distinguish green eligibility from purchased energy. Propose alternatives separately and request approval.
- Separate same-plan NPV without bonus from a fully reoptimized zero-weight plan. Compute required subsidy, excess and windfall on consistent tax basis. Positive NPV without bonus and actual benefit change are distinct questions.

## Deliver

Provide a source/parameter ledger, independently reconciled cash flow, technology margin table, price-quality assessment, alternative hypotheses, minimal justified experiments and criteria for approval. Report whether a problem is economic, technical or not yet established. Do not select new CAPEX/price merely for an expected installation.

## References (verify applicability before use)

- PNNL, Sheridan et al., [Distributed Wind Market Report: 2024 Edition, PNNL-36057](https://www.pnnl.gov/publications/distributed-wind-market-report-2024-edition). Compare small-distributed project scale and cost year; historical source, not a current supplier quote.
- NLR (formerly NREL), ATB 2024 [Commercial PV](https://atb.nlr.gov/electricity/2024/commercial_pv) (DC basis, 2022 base) and [Commercial Battery Storage](https://atb.nlr.gov/electricity/2024/commercial_battery_storage) (duration, cost and O&M assumptions). Check the exact dataset and scope; newer releases do not automatically replace approved parameters.
- [REopt Web Tool User Manual](https://reopt.nlr.gov/tool/reopt-user-manual.pdf): site-scale economics and default-cost assumptions. Historical REopt component costs/normalization in CONTEXT.md derive from project records; recheck exact edition/table if repricing.
- MISO, [Market Reports](https://help.misoenergy.org/knowledgebase/article/KA-01518/en-us); EIA, [Real-time Operating Grid](https://www.eia.gov/electricity/gridmonitor/). Data provenance starting points, not proof of direct DER compensation.
- Project CONTEXT.md sections 7–9 and financial_parameter exports: adopted model and baseline. Preserve historical 2022 USD convention.
