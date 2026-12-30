---
name: mathematical-optimization
description: "Audit, formulate, and test LI4DER optimization models for DER investment and dispatch. Use for LP/MILP, CPLEX, infeasibility, zero Wind or BESS investment, objective coefficients, duals, reduced costs, numerical conditioning, Benders decomposition, scalability or solver performance. Do not use as a substitute for electrical AC validation or market-price research."
---

# Mathematical optimization — LI4DER

## Entry and scope

- Read the relevant clauses of root AGENTS.md, CONTEXT.md and ROADMAP.md. Locate the current Git working tree; use code/LI4DER.py, not a numbered historical script. Search functions and model builders rather than loading every file.
- Default to read-only diagnosis. Report proposed mathematical changes and seek approval for substantive methodology changes before editing. Never force positive investments, alter costs to manufacture an outcome, silently relax physics, or change the licensed Python 3.10 / CPLEX setup.
- Use the selected run under code/results/ only; read solver statistics, experimental design, primal audit, capacities and NPV reconciliation before reading detailed arrays. Preserve existing output signatures and archive old runs locally.

## Formulation audit

1. Reconstruct a compact formulation table: index sets (bus, phase, season, representative day, hour), variables, domains, units, bounds, objective coefficient units and each coupling constraint. Link to actual functions/line ranges (historical function names include annual_model, economic_diagnostics and storage_upper_bound; locate live equivalents).
2. Separate first-stage shared PV kW, Wind kW, BESS kW and BESS kWh from scenario-specific second-stage operation. Verify nonanticipativity of capacities, not equality of dispatch. Confirm Pmax applies to renewable AC nameplate (PV+Wind), not BESS, while connection hardware limits still apply. Verify all seasons enter the NPV; a season display option is not a separate planning solve.
3. Audit objective signs, time step, scenario weights, year count, discount and units. If the implementation minimizes negative NPV, convert objective and marginal signs consistently. Cross-check independently from schedules and economic inputs, then distinguish scheduled vs AC-measured NPV.
4. Check zero capacity implies zero operation; availability, curtailment, charge/discharge exclusivity, SOC limits, duration and shared site capacity. Examine big-M bounds and selectively added disjunctions; use valid physical bounds, not arbitrary huge constants. At negative prices simultaneous charging/discharging can create artificial value in relaxed models; explicitly test it. Confirm whether a solved instance is LP or MILP; do not infer integrality from the model label.
5. Test extreme cases without changing research inputs: zero weights, one positive power/energy resource in a fixed diagnostic plan, binding Pmax, one synthetic short price profile labelled test only, and no-DER network reference. Compare relaxed/no-network upper bounds with constrained results. Diagnose infeasibility using CPLEX conflict refiner or a separately labelled diagnostic relaxation; never present relaxed constraints as accepted operation.

## Zero-investment decision tree

- Establish whether solver returned optimal, feasible with gap, time-limited, infeasible or failed and whether OpenDSS passed. Zero capacity is not sufficient evidence of optimality.
- Inspect the annual economic screen and whether it bypassed solving. A seasonal bound cannot certify an annual decision. A valid global zero certificate needs a feasible zero plan and an upper bound (net of all attributable costs and including all eligible revenues) on every feasible positive investment improvement; independent technology bounds are sufficient only if they also bound joint/hybrid effects. Negative isolated margins alone are not a proof. Retire/rederive the screen after changing subsidies, storage chronology or coupled revenues. Compare with --no-economic-screen in a compatible *separate run*.
- In an LP, inspect reduced costs/bound multipliers and active constraints with the solver's objective direction. A marginally negative investment return at one optimum is local evidence; a zero reduced cost can signal alternative optima. In an MILP use a fixed-integer LP or relaxation only if labelled; never claim the dual of a discrete model is a general shadow price.
- Compare a controlled fixed Wind/BESS diagnostic, a network-unconstrained upper bound and the full problem. Fixed plans test feasibility and accounting, not optimal adoption. Separate economic insufficiency, competing PV/Pmax, a binding network limit, and bugs. Compare location and dispatch as well as capacities.
- Distinguish a finite difference of the optimum with respect to an incentive weight from a shadow price of a named constraint. Check active-set changes and perturb both directions when feasible.

## Scalability and Benders

- Measure model generation, presolve/solve, cut separation, AC and I/O separately. Log rows, columns, nonzeros, integer variables, RSS/peak memory when available, solver version, threads, gap and time. Do not extrapolate a single solve as guaranteed runtime.
- Prefer sparse matrices, valid bounds, model reuse, cut separation and scenario reduction. The recorded historical LP baseline solved quickly enough that Benders was not required then.
- If a demonstrated bottleneck warrants decomposition, propose a capacity master with recourse-value variables and disjoint scenario/period dispatch subproblems. For minimization with continuous linear recourse, a dual-feasible multiplier of Wy >= h-Tx yields an optimality lower cut on recourse; prove the sign/domain and feasibility cuts for the actual model before implementation. Reverse bounds consistently for maximizing NPV. Include scenario probabilities and financial discount exactly once. Chronological SOC coupling breaks independence of daily subproblems unless state links are handled.
- Do not apply classical LP Benders to integer recourse as if duals were available. Consider integer/logic-based approaches, valid LP bounds or an exact reformulation only with evidence. CPLEX automatic partitioning options depend on version and variable types; check the installed 22.1.1 documentation. Validate against the monolithic small case, compare objective, capacity, feasible dispatch, lower/upper bounds and gap before any full sweep.

## Deliver

Return an issue table (finding, evidence, severity, proposed correction, test and cost), equation/variable map, solver status with bounds/residuals and explicit unresolved assumptions. Recommend the smallest warranted correction, not mandatory installation of Wind/BESS. Run smoke/regression tests only within approved scope; do not run 1,875 cases by default.

## Technical references (consult only as needed)

- IBM, CPLEX 22.1.1, [Conflict Refiner](https://www.ibm.com/docs/en/icos/22.1.1?topic=concepts-conflict-refiner-in-cplex): diagnose mutually inconsistent bounds/constraints, not a prescription to discard them.
- IBM, [Benders strategy](https://www.ibm.com/docs/en/cofz/22.1.2?topic=parameters-benders-strategy): reference for partition choices; 22.1.2 page, confirm actual options in 22.1.1 before coding.
- SciPy, [linprog HiGHS](https://docs.scipy.org/doc/scipy/reference/optimize.linprog-highs.html): LP signs, marginals and residuals; confirm installed API version.
- Project CONTEXT.md sections 7–10 and ROADMAP.md decomposition/verification sections: source of model-specific assumptions and historic diagnostics, not external literature.
