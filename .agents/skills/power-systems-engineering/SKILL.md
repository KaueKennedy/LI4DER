---
name: power-systems-engineering
description: "Audit LI4DER distribution-network physics and DER interconnection in the Iowa 240-bus OpenDSS model. Use for LinDistFlow, multiphase OPF, transformers, voltage, thermal limits, power balance, losses, Volt-VAR, BESS and generator dispatch replay, AC feasibility, electrical vulnerability and Grid/Capacity services. Do not use to justify prices or to claim dynamic grid-code compliance."
---

# Power systems engineering — LI4DER

## Entry and invariants

- Read only relevant AGENTS.md, CONTEXT.md, ROADMAP.md and code/LI4DER.py functions (network, dispatch, AC validation and eligibility). Use the selected run's network_audit, network_zones, phase_branches, hourly_results, validated_dispatch and AC_* files; summarize large files programmatically.
- Preserve original Iowa Master.dss and its redirects; compile them directly in OpenDSS, not a synthetic reconstructed grid. Run changes in solver memory or authorized experiment directories. Do not modify original network files or include them in Git.
- The historical reference has 436 electrical buses including transformer sides, 194 loads, 1,176.517 kW and 434 eligible sites; verify the actual live circuit instead of hard-coding these counts. The historical engineering limits are 0.95–1.05 pu and physical connection limits; check latest approved settings in CONTEXT.md and code. No hidden load shedding or overload slack.

## Network extraction and model audit

1. Confirm Master.dss redirects, source, topology, normally-open devices and islands. Check each phase/node map, bus name convention, grounding/neutral, primary/secondary voltage bases, transformer winding connections/ratios/taps, phase allocation and coordinates. Distinguish circuit bus names from bus-phase nodes. Validate connectivity to the source for served loads.
2. Reconcile nameplate and actual demand kW/kvar, per-phase versus total quantities, line impedances and units/lengths, ampacity/normative rating and transformer kVA. Audit voltage conversions (line-to-line vs line-to-neutral, pu base and squared-voltage formulations). Verify phase-specific injections and reverse power flow signs. Do not apply balanced positive-sequence equations to an unbalanced circuit without documenting the approximation.
3. Reconstruct the active linear power balance and voltage drop equations from the script, including the AC reference anchor, source and losses treatment. Compare a few phases/branches to the original OpenDSS case. The textbook radial balanced DistFlow model is a foundation, not proof that a specific phase-wise adaptation is correct. Audit mutual coupling and phase-specific error; preserve hardware constraints.
4. Check PV/Wind/BESS active and reactive dispatch, inverter capability and shared connection limits. A kW bound is not automatically a kVA bound; independently check voltage, phase currents and transformer load. Validate BESS injection positive on discharge and negative on charge. Distinguish generation, net DER injection and feeder import, and do not estimate a nodal export tariff from AC flow.
5. Treat Central/Intermediate/Peripheral and electrical vulnerability as topology/electrical sensitivity; never infer income or socioeconomic disadvantage. Evaluate labels, distances and dV/dP with consistent units and no arbitrary change to installed sites.

## AC replay and diagnostics

- Create the no-DER reference under identical loads, time, regulator/tap/control settings and topology. Record convergence and violations before applying DER injections. If reference itself is invalid, diagnose rather than declaring zero investment AC-feasible.
- Replay scheduled power at each validated hour and original phase connection. Control iterations and mode (snapshot vs time-series) must be explicit; reset or propagate states consistently. Check sign convention (OpenDSS elements may report terminal power into the element), voltage base and source import including losses. Reconcile load + losses + net exports/imports. Check hour identity, same scenario IDs, active/reactive injections, min/max per-phase V, current and equipment loading. Do not count skipped/unconverged hours as valid.
- Compare linear and AC predictions: V deviation, loss/error, overload, measured vs scheduled net energy/NPV. Record worst bus/phase/branch/hour, counts, extent and units. Confirm limits with tolerance justified from solver and model. Run corrective separation/reoptimization only as authorized, record each cut/retry and before/after results; never silently clip dispatch.
- Initial fixed diagnostic can use small PV+Wind+BESS capacities to check electrical feasibility and accounting independently of optimal sizing. Use one day per season (96 states) as smoke; baseline five days per season (480 states). Verify statuses for every state before calling a plan AC feasible.
- Distinguish successful AC screening of a scheduled plan from AC OPF optimality, dynamic simulation, protection or grid-code certification. Volt-VAR category B in this project is a stationary control proxy; verify any standards table or revision directly before changing settings. Account for inverter capability and sign of Q.
- Investigate the Grid and Capacity bonuses vs actual realized service: compare AC loss/load/voltage with no-DER reference, identify counterexamples where an ex-ante eligibility proxy pays even when realized service is negative. Historical baseline had increased losses; don't hide a negative avoided-loss value. No change to eligibility or bonus rate without approval.

## Deliver

Return a network/physics audit, unit/sign reconciliation, AC pass counts and worst violations, linear-to-AC discrepancy, evidence paths and a minimal correction plan. If electrical feasibility cannot be verified, say so. For economics of non-installation coordinate with energy-economics and mathematical-optimization rather than relaxing limits.

## Technical references

- EPRI OpenDSS, [Power Flow](https://opendss.epri.com/PowerFlow.html) and [The solution algorithm](https://opendss.epri.com/Thesolutionalgorithm.html): distribution power-flow methodology, including unbalanced and networked models.
- Baran, M. E.; Wu, F. F. (1989). Optimal sizing of capacitors placed on a radial distribution system. IEEE Transactions on Power Delivery, 4(1), 735–743. [DOI 10.1109/61.19266](https://doi.org/10.1109/61.19266). Foundation for DistFlow, not a full unbalanced formulation.
- IEEE Std 1547-2018, Table 8: reference recorded by the LI4DER project for steady-state Volt-VAR Category B. Obtain the authorized standard before changing points or claiming normative compliance; no claim that full text was inspected here.
- CONTEXT.md sections 6–10 and the live OpenDSS network files are project-specific evidence.
