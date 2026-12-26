# Graph Report - ReplaySemantics-main  (2026-11-19)

## Corpus Check
- 165 files · ~126,405 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 76 file(s) not represented in the graph (top: .jsonocel 62, .csv 7, (none) 2)
- WARNING: 76 of 241 files seen (32%) have no supported extractor and are missing from this graph entirely. It may look complete while representing only part of the codebase.

## Summary
- 1945 nodes · 5216 edges · 84 communities (77 shown, 7 thin omitted)
- Extraction: 94% EXTRACTED · 6% INFERRED · 0% AMBIGUOUS · INFERRED: 299 edges (avg confidence: 0.9)
- Token cost: 1,319,423 input · 0 output

## Community Hubs (Navigation)
- Frontend Calc Self-Check
- Benchmark Case Generator
- Run Case and Shapley Stand-in
- App Routes and History Page
- Event Graph and Candidates
- Project Docs and Benchmark v2
- Frontend Packages and Login
- Verdict Cards and Replay Graph
- Replay Operator and State
- Scenario and Influence Tests
- Account API Tests
- Replay API Tests
- Reference Truth Simulator
- Card Components and Mock Data
- FastAPI App Setup
- OCEL Ingestion Tests
- Correction Functions
- Matrix Benchmark Evaluation
- OCEL 2.0 JSON Schema
- Flow Graph Nodes
- Multi-Edit Propagation
- Constraint Extraction
- Account Endpoints
- Loss and Compliant State
- Ordering Benchmark Tests
- Corrected Ledger and Case IO
- Data Models and Export
- Policy Domain Corrections
- Policies Page and Status States
- SQLite Account Store
- Replay Trace and Animations
- Benchmark Verdict Endpoints
- Benchmark Manifest
- Event Explanations
- Domain Value Helpers
- Confluence Checker Tests
- Replay Unit Tests
- Case Limits
- Landing Swap Demo
- Legitimate Orders
- Confluence Checker Core
- Log Source Download Guard
- Ordering Rule Schema
- SAP VBFA Converter
- Screenshot: Change Panel
- Analysis and Scenario Endpoints
- Ledger Tests
- Swap and Real-Data Scope Tests
- Edit and Pair-Run Endpoints
- Firebase Auth Check
- History Compare
- Policy Rules
- Screenshot: Replay Step-Through
- Event Protocol
- Case Verdict and Coalitions
- Screenshot: Blocked Verdict
- Screenshot: Pass Verdict
- Log Upload and URL Load
- Policy Schema: Activities
- Influence Map
- Screenshot: Partial 3-Hop
- Screenshot: Policy-Ordered
- Screenshot: No-Ordering Policy
- App Layout and Navigation
- OCEL Validation Report
- Screenshot: Pair Run
- Screenshot: Real Verdict Cases
- Policy Schema: Numeric Limits
- Screenshot: Real SAP Case
- Case Graph Builder
- Policy Schema: Lists
- Multi-Hop Case Tests
- Screenshot: Class and Hops
- Screenshot: Ordering Rules
- Active Log Scoping
- Policy Schema: Versioning
- Policy Schema Root
- Case Policy
- Policy Schema: Discounts
- Confluence State Keys
- Transfer-Function Interface

## God Nodes (most connected - your core abstractions)
1. `DomainContext` - 56 edges
2. `Card()` - 47 edges
3. `load_benchmark_case()` - 47 edges
4. `CaseState` - 44 edges
5. `ReplayFlow()` - 40 edges
6. `ObjectCentricGraph` - 40 edges
7. `ReplayOperator` - 40 edges
8. `load_benchmark_index()` - 38 edges
9. `Scenario()` - 36 edges
10. `run_scenario()` - 36 edges

## Surprising Connections (you probably didn't know these)
- `Corrected ledger C` --semantically_similar_to--> `REF start node (fixed case values)`  [INFERRED] [semantically similar]
  docs/benchmark_v2.md → CHANGES_ui_flow.md
- `test_manifest_seal_and_determinism()` --calls--> `generate_benchmark()`  [EXTRACTED]
  tests/test_ordering_benchmark.py → src/policy_engine/benchmark/generator.py
- `make()` --calls--> `build_case()`  [INFERRED]
  tests/test_confluence.py → src/policy_engine/case_builder.py
- `make()` --calls--> `build_case()`  [INFERRED]
  tests/test_policy_domain.py → src/policy_engine/case_builder.py
- `test_stacking_mode_controls_whether_slots_interact()` --calls--> `build_case()`  [INFERRED]
  tests/test_policy_domain.py → src/policy_engine/case_builder.py

## Import Cycles
- 2-file cycle: `src/api/account.py -> src/api/app.py -> src/api/account.py`

## Hyperedges (group relationships)
- **Order-sensitivity pipeline: structural locks -> permutable pairs -> swappable pairs -> verdict** — docs_month3_handoff_to_member2_given_constraints, docs_month3_handoff_to_member2_permutable_pairs, docs_benchmark_v2_swappable_pair, readme_verdict_classes [INFERRED 0.85]
- **Benchmark evaluation: case matrix, large cases, oracle, baselines, policies** — readme_benchmark, docs_benchmark_v2_case_matrix, docs_benchmark_v2_large_specs, readme_reference_sim_oracle, readme_naive_baselines, readme_policies [INFERRED 0.85]
- **Swap-and-Edit Analysis Flow** — docs_screenshots_analysis_change_description_swap_and_edit_blocked, docs_screenshots_analysis_change_run_a_pair_both_orders, docs_screenshots_analysis_change_change_panel, docs_screenshots_analysis_change_swap_vs_edit_sequence [EXTRACTED 1.00]
- **Replay analysis order-sensitivity flow** — docs_screenshots_analysis_pair_run_final_node_loss_split, docs_screenshots_analysis_pair_run_policy_summary, docs_screenshots_analysis_pair_run_swappable_pairs, docs_screenshots_analysis_pair_run_swap_and_edit_description, docs_screenshots_analysis_pair_run_run_pair [EXTRACTED 1.00]
- **Replay Analysis report sections (nodes, final loss split, policy summary, swappable pairs)** — docs_screenshots_analysis_partial_3hop_corrected_input_nodes, docs_screenshots_analysis_partial_3hop_loss_split, docs_screenshots_analysis_partial_3hop_policy_summary, docs_screenshots_analysis_partial_3hop_swappable_pairs [EXTRACTED 1.00]
- **Synthetic cases evaluated by confluence checker into verdicts under a policy version** — docs_ui_screenshots_cases_real_verdicts_synthetic_benchmark_cases, docs_ui_screenshots_cases_real_verdicts_confluence_checker, docs_ui_screenshots_cases_real_verdicts_verdict_pass_policy_ordered_blocked, docs_ui_screenshots_cases_real_verdicts_policy_version [INFERRED 0.85]
- **Replay verdict pipeline producing BLOCKED outcome** — docs_ui_screenshots_console_blocked_pipeline_stages, docs_ui_screenshots_console_blocked_order_sensitivity, docs_ui_screenshots_console_blocked_blocked_verdict, docs_ui_screenshots_console_blocked_attribution_withheld [INFERRED 0.85]
- **Replay console verdict flow: case + parameters through pipeline to verdict** — docs_ui_screenshots_console_pass_synthetic_benchmark_case, docs_ui_screenshots_console_pass_replay_parameters, docs_ui_screenshots_console_pass_pipeline_stages, docs_ui_screenshots_console_pass_verdict_panel [INFERRED 0.85]
- **Policy-ordered verdict derivation** — docs_ui_screenshots_console_policy_ordered_swap_pair_check, docs_ui_screenshots_console_policy_ordered_policy_p_2026_q3_001, docs_ui_screenshots_console_policy_ordered_coalition_values, docs_ui_screenshots_console_policy_ordered_policy_ordered_verdict [INFERRED 0.85]
- **Replay console analysis views for case e34** — docs_ui_screenshots_console_real_sap_e34_candidate_graph, docs_ui_screenshots_console_real_sap_e34_constraint_explanations, docs_ui_screenshots_console_real_sap_e34_payment_routes [INFERRED 0.85]
- **Replay console step-through flow: parameters, case, graph, step panel** — docs_ui_screenshots_console_replay_step_through_replay_parameters, docs_ui_screenshots_console_replay_step_through_case_rsc_2026_00121, docs_ui_screenshots_console_replay_step_through_event_dependency_graph, docs_ui_screenshots_console_replay_step_through_replay_step_through_panel [INFERRED 0.85]
- **Policy versions spanning full, partial, and no canonical ordering** — docs_ui_screenshots_policies_no_ordering_policy_p_2026_q3_001, docs_ui_screenshots_policies_no_ordering_policy_p_2026_q3_002, docs_ui_screenshots_policies_no_ordering_policy_p_2026_q3_003 [EXTRACTED 1.00]
- **Policy versions with varying canonical-order coverage** — docs_ui_screenshots_policies_ordering_rules_policy_p_2026_q3_001, docs_ui_screenshots_policies_ordering_rules_policy_p_2026_q3_002, docs_ui_screenshots_policies_ordering_rules_policy_p_2026_q3_003 [EXTRACTED 1.00]

## Communities (84 total, 7 thin omitted)

### Community 0 - "Frontend Calc Self-Check"
Cohesion: 0.07
Nodes (62): bd, calcReplay, cs, ns, pn, rows, sample, steps (+54 more)

### Community 1 - "Benchmark Case Generator"
Cohesion: 0.07
Nodes (45): _adjustment(), assign_timestamps(), _attr_list(), _base(), _both_specs(), build_draft(), build_matrix_draft(), build_multihop_draft() (+37 more)

### Community 2 - "Run Case and Shapley Stand-in"
Cohesion: 0.06
Nodes (28): score_case(), naive_sequential(), naive_split(), _players(), _aggregate(), main(), _predict(), _print() (+20 more)

### Community 3 - "App Routes and History Page"
Cohesion: 0.09
Nodes (50): App(), AppRoutes(), Page(), SUBTITLES, TITLES, LoadLog(), logSummary(), ApiError (+42 more)

### Community 4 - "Event Graph and Candidates"
Cohesion: 0.07
Nodes (18): extract_candidate_events(), rank_candidates(), EventNode, ObjectCentricGraph, ObjectNode, hop_profile(), _is_active(), limit_report() (+10 more)

### Community 5 - "Project Docs and Benchmark v2"
Cohesion: 0.05
Nodes (42): CHANGES_benchmark_v2 (benchmark v2 + Replay Analysis drop), CHANGES_ui_flow (Replay flow redesign), REF start node (fixed case values), Replay Console flow (OCEL table -> nodes -> stages -> replay strip -> verdict tabs), Benchmark v2 and the Replay Analysis view, 54-case matrix by class and hop, Corrected ledger C, LARGE_SPECS (6 larger cases RSC-2026-00055..00060) (+34 more)

### Community 6 - "Frontend Packages and Login"
Cohesion: 0.06
Nodes (45): dependencies, firebase@^13.1.0, lucide-react@^0.395.0, react@^18.3.1, react-dom@^18.3.1, react-router-dom@^6.24.1, reactflow@^11.11.4, recharts@^2.12.7 (+37 more)

### Community 7 - "Verdict Cards and Replay Graph"
Cohesion: 0.12
Nodes (37): ConstraintExplanationList(), HowItWorks(), OrderSensitivityCard(), PaymentRoutesCard(), PipelineTimeline(), RefreshButton(), limitsKey(), NO_PAIRS (+29 more)

### Community 8 - "Replay Operator and State"
Cohesion: 0.08
Nodes (8): _state_payload(), IdempotenceResult, _jsonable(), ReplayError, ReplayOperator, ReplayResult, state_differences(), state_to_json()

### Community 9 - "Scenario and Influence Tests"
Cohesion: 0.09
Nodes (30): _d(), _legit_orders(), _order_entry(), run_scenario(), ScenarioError, _change(), root(), test_effect_travels_across_hops_to_the_total() (+22 more)

### Community 10 - "Account API Tests"
Cohesion: 0.10
Nodes (33): _benchmark(), client(), h(), real_firebase(), _swap(), test_a_file_that_is_not_a_log_is_refused_and_not_saved(), test_a_public_link_loads_and_a_web_page_is_explained(), test_a_real_token_is_accepted_without_a_service_account_key() (+25 more)

### Community 11 - "Replay API Tests"
Cohesion: 0.06
Nodes (15): client(), first_case(), _pair_of(), test_edit_endpoint_rejects_bad_edits_with_422(), test_edit_endpoint_runs_one_cascade_for_several_nodes(), test_event_descriptions_and_stage_calculations_match_the_engine(), test_real_vbfa_case_gets_a_clear_422_not_a_vacuous_result(), test_real_vbfa_case_reports_stages_3_to_5_as_not_applicable() (+7 more)

### Community 12 - "Reference Truth Simulator"
Cohesion: 0.12
Nodes (16): _closure(), compliant_net(), compute_truth(), _corrected_ledger(), _Ledger, ledger_truth(), _legit(), loss_of() (+8 more)

### Community 13 - "Card Components and Mock Data"
Cohesion: 0.11
Nodes (26): Card(), ConstraintSummaryCard(), ToggleMore(), EventDescriptionCard(), Row(), Section(), HowItWorksStrip(), STEPS (+18 more)

### Community 14 - "FastAPI App Setup"
Cohesion: 0.09
Nodes (18): _case_list_cached(), to_case(), dashboard(), _full_graph(), get_case_list(), get_case_state(), get_graph(), get_hop_profile() (+10 more)

### Community 15 - "OCEL Ingestion Tests"
Cohesion: 0.08
Nodes (21): load_ocel(), _read_raw_ocel(), vbfa_graph(), rich_extraction(), vbfa_graph(), sample_graph(), test_events_before_excludes_target_and_later_events(), test_unknown_event_id_raises() (+13 more)

### Community 16 - "Correction Functions"
Cohesion: 0.10
Nodes (19): _adjustment(), CorrectionSpec, _currency(), _discount(), _price(), _quantity(), _rounding(), spec_for_activity() (+11 more)

### Community 17 - "Matrix Benchmark Evaluation"
Cohesion: 0.08
Nodes (14): load_truth(), SealError, verify_seal(), root(), test_60_cases_and_quotas(), test_depth_is_the_deepest_correctable_event(), test_quota_check_fails_loudly(), test_seal_is_line_ending_independent() (+6 more)

### Community 18 - "OCEL 2.0 JSON Schema"
Cohesion: 0.08
Nodes (34): items, type, items, type, items, type, type, properties (+26 more)

### Community 19 - "Flow Graph Nodes"
Cohesion: 0.11
Nodes (26): ConstraintTabs(), AFFECTED_STYLE, EventNode(), FLOW_STYLE, NODE_HEIGHT, NODE_WIDTH, SCENARIO_STYLE, FIT (+18 more)

### Community 20 - "Multi-Edit Propagation"
Cohesion: 0.10
Nodes (19): cascade_edit(), _coerce(), propagate_multi(), PropagationError, PropagationResult, validate_edits(), ev(), manual_full_cascade() (+11 more)

### Community 21 - "Constraint Extraction"
Cohesion: 0.12
Nodes (16): CandidateExtractionResult, ConstraintExtractionResult, export_constraints(), extract_constraints(), PermutablePair, StructuralConstraint, lock_pairs_on_full_set(), OCELEvent (+8 more)

### Community 22 - "Account Endpoints"
Cohesion: 0.11
Nodes (19): ActionRequest, compare_actions(), CompareRequest, _core(), delete_actions(), DeleteRequest, get_history(), get_logs() (+11 more)

### Community 23 - "Loss and Compliant State"
Cohesion: 0.17
Nodes (9): CaseModel, apply_correction(), compliant_state(), CaseState, compute_net(), coalition_value(), compliant_net(), deviation() (+1 more)

### Community 24 - "Ordering Benchmark Tests"
Cohesion: 0.12
Nodes (19): build_case(), classify_case(), list_policies(), load_policy(), case(), ev(), probe(), test_classify_case_takes_worst_subset() (+11 more)

### Community 25 - "Corrected Ledger and Case IO"
Cohesion: 0.12
Nodes (17): is_exempt(), LoadedCase, classify(), _Ctx, _describe(), _fine(), ledger_view(), _money() (+9 more)

### Community 26 - "Data Models and Export"
Cohesion: 0.12
Nodes (6): export_processed(), OCELValidationError, _to_internal_representation(), E2ORelation, ObjectCentricLog, OCELObject

### Community 27 - "Policy Domain Corrections"
Cohesion: 0.18
Nodes (23): apply_corrections(), CaseReference, _adj_case(), _commutes(), ev(), make(), net_after(), test_absent_stages_are_derived_fresh_not_stale() (+15 more)

### Community 28 - "Policies Page and Status States"
Cohesion: 0.19
Nodes (23): EmptyState(), ErrorState(), Loader(), LoadingState(), mockAttributionFor(), previewPolicyVersionFor(), getCases(), getPolicies() (+15 more)

### Community 29 - "SQLite Account Store"
Cohesion: 0.14
Nodes (15): delete_all_actions(), add_action(), _db(), delete_actions(), get_actions(), latest_action(), list_actions(), list_logs() (+7 more)

### Community 30 - "Replay Trace and Animations"
Cohesion: 0.17
Nodes (20): AnimatedNumber(), CalcTable(), ReplayStrip(), EXACT_FIELDS, fmtField(), IconBtn(), ReplayTraceCard(), StageArrow() (+12 more)

### Community 31 - "Benchmark Verdict Endpoints"
Cohesion: 0.12
Nodes (13): _benchmark_case_rows(), benchmark_verdicts(), _checked_case_cached(), _class_chip(), _hint_limits(), list_benchmark_cases(), _warm_benchmark_cache(), BenchmarkNotFound (+5 more)

### Community 32 - "Benchmark Manifest"
Cohesion: 0.08
Nodes (23): BOTH, DIRECT_FIX, MULTI_EDIT_ONLY, SWAP_ONLY, 1, 2, 3, 4 (+15 more)

### Community 33 - "Event Explanations"
Cohesion: 0.21
Nodes (11): _with_calculations(), describe_events(), describe_reference(), fmt(), fmt_plain(), _gross_expr(), _line(), pct() (+3 more)

### Community 34 - "Domain Value Helpers"
Cohesion: 0.30
Nodes (12): adjustment_total(), D(), discount_after_tax(), discount_total(), fx_rate(), gross_amount(), net_components(), _own() (+4 more)

### Community 35 - "Confluence Checker Tests"
Cohesion: 0.15
Nodes (17): ev(), make(), _probe_net(), test_a_pair_extraction_called_locked_cannot_be_reported_order_sensitive(), test_a_structural_lock_removes_the_disagreement_by_removing_the_choice(), test_case_verdict_is_the_worst_subset_and_attribution_follows_it(), test_checker_agrees_with_the_brute_force_probe_on_every_benchmark_subset(), test_eight_free_events_use_a_small_fraction_of_the_brute_force_replays() (+9 more)

### Community 36 - "Replay Unit Tests"
Cohesion: 0.16
Nodes (15): ev(), loaded(), operator(), test_bad_subsets_and_orders_are_rejected(), test_case_with_no_correctable_events_is_not_replayable(), test_default_order_is_canonical_stage_order_upstream_first(), test_empty_subset_is_the_observed_state(), test_full_canonical_replay_reaches_the_compliant_net() (+7 more)

### Community 37 - "Case Limits"
Cohesion: 0.19
Nodes (16): load_benchmark_case(), _case(), client(), root(), test_analysis_marks_partial_and_still_answers(), test_api_class_chips_and_new_endpoints(), test_api_limits_apply_to_benchmark_cases_and_are_part_of_the_cache_key(), test_default_is_three_hops_and_no_event_cap() (+8 more)

### Community 38 - "Landing Swap Demo"
Cohesion: 0.17
Nodes (16): EventChip(), POSTED, Segmented(), SwapDemo(), SWAPPED, Reveal(), useReveal(), BENCH (+8 more)

### Community 39 - "Legitimate Orders"
Cohesion: 0.15
Nodes (9): _has_cycle(), legitimate_orders(), OrderResolution, probe_subset(), _reaches(), resolve_order(), SubsetProbe, _topological() (+1 more)

### Community 40 - "Confluence Checker Core"
Cohesion: 0.19
Nodes (4): ConfluenceChecker, differ(), enabled(), ConfluenceInvariantError

### Community 41 - "Log Source Download Guard"
Cohesion: 0.18
Nodes (6): check_public_url(), clean_label(), download(), extension_of(), LogSourceError, _name_from()

### Community 42 - "Ordering Rule Schema"
Cohesion: 0.15
Nodes (8): OrderingRule, need(), PolicyValidationError, test_cyclic_canonical_ordering_rejected(), test_fingerprint_stable_and_sensitive_and_case_overlay_does_not_bump_policy(), test_invalid_policies_rejected(), test_missing_remediation_cost_defaults_to_one_with_warning(), test_transfer_function_is_pure_and_uses_own_attrs()

### Community 43 - "SAP VBFA Converter"
Cohesion: 0.18
Nodes (6): build_vbfa_ocel_file(), convert_vbfa_to_ocel(), register_object(), filter_vbfa(), _label(), load_vbfa_raw()

### Community 44 - "Screenshot: Change Panel"
Cohesion: 0.15
Nodes (16): Auditor Role, Authoritative vs Not Authoritative Order, Cascade Re-derivation of Dependents, Change Panel - Edit Several Values and Re-derive Posted Amounts, Description Section: Swap and Edit -- BLOCKED, e5 Apply Discount, e6 Apply Tax Code, e8 Adjust Quantity (+8 more)

### Community 45 - "Analysis and Scenario Endpoints"
Cohesion: 0.17
Nodes (10): _add_reference_node(), _analysis_cached(), _benchmark_case(), _benchmark_replay_response(), get_analysis(), get_scenario(), _ledger_view_cached(), _load_benchmark_case_cached() (+2 more)

### Community 46 - "Ledger Tests"
Cohesion: 0.26
Nodes (14): analyse(), _lc(), _pairs(), root(), test_analysis_agrees_with_the_oracle_on_every_case(), test_blocked_pair_has_no_authoritative_order(), test_change_swap_edit_sequences_and_agreement(), test_change_validation() (+6 more)

### Community 47 - "Swap and Real-Data Scope Tests"
Cohesion: 0.21
Nodes (9): graph(), _amounts(), _inputs(), _lc(), _posted(), test_case_40_rounding_first_keeps_its_recorded_value(), test_no_order_ever_changes_a_recorded_input(), test_only_tax_before_a_discount_moves_a_value() (+1 more)

### Community 48 - "Edit and Pair-Run Endpoints"
Cohesion: 0.15
Nodes (7): _snapshot(), ChangeRequest, edit_case(), EditRequest, get_pair_run(), post_change(), LedgerError

### Community 49 - "Firebase Auth Check"
Cohesion: 0.18
Nodes (4): _app(), AuthError, _NoCredential, verify_token()

### Community 50 - "History Compare"
Cohesion: 0.24
Nodes (10): compare(), _findings(), spread(), _money(), _num(), _signed(), snapshot_change(), snapshot_pair() (+2 more)

### Community 51 - "Policy Rules"
Cohesion: 0.21
Nodes (3): _policy_edge_rule(), CorrectionRule, Policy

### Community 52 - "Screenshot: Replay Step-Through"
Cohesion: 0.16
Nodes (13): Auditor User Role, Case RSC-2026-00121 (synthetic benchmark, policy P-2026-Q3-003), Compliant Total, Event Dependency Graph (e1-e4 into target e5 Post Invoice), Order Sensitivity Classification Legend (order-independent, policy-ordered, blocked, approved exception, context), Pipeline Stage Bar (Extraction, Candidate Identification, Order Constraints, Confluence Checks, Policy Resolution, Verdict), Replay Console Page, Replay Parameters (max_events, min_events, max_hops) (+5 more)

### Community 53 - "Event Protocol"
Cohesion: 0.16
Nodes (6): EventLike, _raw_fields(), need(), DomainModelError, LossSpec, test_threshold_requires_amount()

### Community 55 - "Screenshot: Blocked Verdict"
Cohesion: 0.20
Nodes (10): Replay Console Screenshot (Blocked Verdict), App Sidebar Navigation (Dashboard, Cases, Replay Console, Replay Graph, Attribution, Policies, Audit Log, Settings), Attribution Withheld, Coalition Values v(S) over 16 subsets, Event Dependency Graph (e1-e4 corrections into e5 Post Invoice target), Order Sensitivity Classification (order-independent, policy-ordered, blocked, approved exception, context), Replay Pipeline Stages (Extraction, Candidate Identification, Order Constraints, Confluence Checks, Policy Resolution, Verdict), Replay Console Page (+2 more)

### Community 56 - "Screenshot: Pass Verdict"
Cohesion: 0.21
Nodes (11): Attribution Layer (pending, Member 3), Coalition Values v(S) over correctable-event subsets, Event Dependency Graph (e1-e4 corrections into target e5 Post Invoice), Order Sensitivity Classes (order-independent, policy-ordered, blocked, approved exception, context), Replay Pipeline Stages (Extraction, Candidate Identification, Order Constraints, Confluence Checks, Policy Resolution, Verdict), Policy P-2026-Q3-001, Replay Console (PASS verdict screenshot), Replay Parameters (max_events, min_events, max_hops) (+3 more)

### Community 57 - "Log Upload and URL Load"
Cohesion: 0.23
Nodes (7): _adopt_file(), _check_platform(), current_user(), load_from_upload(), load_from_url(), data_dir(), upload_dir()

### Community 58 - "Policy Schema: Activities"
Cohesion: 0.17
Nodes (12): type, type, type, properties, enum, activity, correction_id, description (+4 more)

### Community 59 - "Influence Map"
Cohesion: 0.32
Nodes (5): build_influence(), _d(), _is_num(), _s(), _signed()

### Community 60 - "Screenshot: Partial 3-Hop"
Cohesion: 0.27
Nodes (10): ReplaySemantics top navigation (Dashboard, Cases, Replay Console, Replay Analysis, Replay Graph, Attribution, Corrected Scenario, System), Auditor user role, Case RSC-2026-00054 (Swap and edit, BLOCKED, 5 hops), Nodes: corrected inputs and posted amounts, Final node loss split (posted vs compliant total, realised loss), max_hops / min_events / max_events replay parameters, Policy summary (PASS / POLICY-ORDERED / BLOCKED over subsets), Reachability by hop with suggested max_hops (+2 more)

### Community 61 - "Screenshot: Policy-Ordered"
Cohesion: 0.22
Nodes (9): Attribution Layer (Member 3, pending), Coalition Values v(S) over Correctable Event Subsets, Replay Pipeline Stages (Extraction, Candidate Identification, Order Constraints, Confluence Checks, Policy Resolution, Verdict), Policy P-2026-Q3-001, Replay Console Page, Replay Event Graph (e1 Apply Discount, e2 Apply Tax Code, e3 Apply Rounding -> e4 Post Invoice target), Replay Console Screenshot (Policy-Ordered Verdict), App Sidebar Navigation (Dashboard, Cases, Replay Console, Replay Graph, Attribution, Policies, Audit Log, Settings) (+1 more)

### Community 62 - "Screenshot: No-Ordering Policy"
Cohesion: 0.24
Nodes (9): Policies Page Screenshot (No Ordering Policy), ReplaySemantics Sidebar Navigation, Corrections Table (price, quantity, discount, tax, ...), Policies Page, Policy P-2026-Q3-001 (Full Canonical Order), Policy P-2026-Q3-002 (Partial Ordering), Policy P-2026-Q3-003 (No Ordering), Policy Parameters (Multiplicative Discount Stacking, ROUND_HALF_UP) (+1 more)

### Community 63 - "App Layout and Navigation"
Cohesion: 0.29
Nodes (7): AppLayout(), TopBar(), isActivePath(), MAIN, SYSTEM, TopNav(), UserMenu()

### Community 64 - "OCEL Validation Report"
Cohesion: 0.27
Nodes (3): OCELValidationReport, validate_ocel(), test_validate_ocel_reports_valid_on_clean_sample()

### Community 65 - "Screenshot: Pair Run"
Cohesion: 0.27
Nodes (10): Replay Analysis Screenshot (Pair Run), ReplaySemantics Top Navigation (Dashboard, Cases, Replay Console, Replay Analysis, Replay Graph, Attribution, Corrected Scenario, System), Auditor Role (logged-in user), Final Node Loss Split (posted vs compliant total), Policy Ordering Rule CO-03, Policy Summary (PASS / POLICY-ORDERED / BLOCKED), Replay Analysis Page, Run a Pair (both orders step by step) (+2 more)

### Community 66 - "Screenshot: Real Verdict Cases"
Cohesion: 0.22
Nodes (10): Auditor User Role, Candidate Events (per case), Cases Page (Blocked filter view), Confluence Checker, Policy Versions (P-2026-Q3-002, P-2026-Q3-003), Real SAP Data Cases, ReplaySemantics Sidebar Navigation (Dashboard, Cases, Replay Console, Replay Graph, Attribution, Policies, Audit Log, Settings), Synthetic Benchmark Cases (RSC-2026-00121..) (+2 more)

### Community 67 - "Policy Schema: Numeric Limits"
Cohesion: 0.20
Nodes (10): maximum, minimum, type, enum, decimals, mode, rounding, properties (+2 more)

### Community 68 - "Screenshot: Real SAP Case"
Cohesion: 0.33
Nodes (9): Candidate Event Graph (e33 -> e32 -> e34), Constraint Explanations Panel, Payment Routes (highest-value route), Six-Stage Replay Pipeline Stepper, Real SAP O2C Event Data, Replay Console Page, Replay Parameters (max_events, min_events, max_hops), Logged-in Auditor Role (+1 more)

### Community 69 - "Case Graph Builder"
Cohesion: 0.25
Nodes (5): build_case_graph(), _event_facts(), _event_payload(), _ocel_table(), _stages_1_to_2b()

### Community 70 - "Policy Schema: Lists"
Cohesion: 0.25
Nodes (9): items, type, items, type, oneOf, required, type, canonical_orderings (+1 more)

### Community 71 - "Multi-Hop Case Tests"
Cohesion: 0.22
Nodes (5): checked(), deep_case(), test_blocked_change_still_explains_but_withholds_shapley(), test_six_larger_cases_up_to_15_events_with_every_verdict(), test_order_sensitive_pairs_exist_at_depth()

### Community 72 - "Screenshot: Class and Hops"
Cohesion: 0.29
Nodes (8): Auditor Role (logged-in user), Cases Page (case browser screenshot), Class / Hops Column, Confluence Checker, Real SAP (VBFA) Cases, Verdict: stages 1-2b only, Top Navigation (Dashboard, Cases, Replay Console, Replay Analysis, Replay Graph, Attribution, Corrected Scenario, System), Verdict Filter Tabs (All / PASS / POLICY-ORDERED / BLOCKED / Real SAP data)

### Community 73 - "Screenshot: Ordering Rules"
Cohesion: 0.32
Nodes (6): Policies Page UI (Canonical Ordering Rules), Policy P-2026-Q3-001 (Full canonical order, benchmark default, 20/21 pairs ordered), Policy P-2026-Q3-002 (Partial coverage: gross->discount->tax, 5/21 pairs), Policy P-2026-Q3-003 (No ordering, baseline for BLOCKED cases), Policy Parameters (effective date, multiplicative discount stacking cap 25%, rounding 2 decimals ROUND_HALF_UP), ReplaySemantics Sidebar Navigation (Dashboard, Cases, Replay Console, Replay Graph, Attribution, Policies, Audit Log, Settings)

### Community 74 - "Active Log Scoping"
Cohesion: 0.29
Nodes (4): ActiveLog, _needs_log(), scope_request(), active_log()

### Community 75 - "Policy Schema: Versioning"
Cohesion: 0.25
Nodes (8): type, pattern, type, properties, effective_from, policy_version, schema_version, const

### Community 76 - "Policy Schema Root"
Cohesion: 0.29
Nodes (6): additionalProperties, description, required, $schema, title, type

### Community 78 - "Policy Schema: Discounts"
Cohesion: 0.33
Nodes (6): type, max_total_discount, stacking, properties, required, type

## Knowledge Gaps
- **56 isolated node(s):** `Replay Console flow (OCEL table -> nodes -> stages -> replay strip -> verdict tabs)`, `OCEL 2.0 event log`, `Naive sequential and naive split baselines`, `Policies P-2026-Q3-001 / -002 / -003`, `Environment configuration (FIREBASE_PROJECT_ID, REPLAY_*, VITE_*)` (+51 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 584 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **7 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `ReplayOperator` connect `Replay Operator and State` to `Run Case and Shapley Stand-in`, `Confluence Checker Tests`, `Replay Unit Tests`, `Case Limits`, `Confluence Checker Core`, `Scenario and Influence Tests`, `Analysis and Scenario Endpoints`, `FastAPI App Setup`, `Confluence State Keys`, `Correction Functions`, `Loss and Compliant State`, `Ordering Benchmark Tests`, `Corrected Ledger and Case IO`?**
  _High betweenness centrality (0.019) - this node is a cross-community bridge._
- **Are the 25 inferred relationships involving `DomainContext` (e.g. with `CaseModel` and `_adjustment()`) actually correct?**
  _`DomainContext` has 25 INFERRED edges - model-reasoned connections that need verification._
- **What connects `Replay Console flow (OCEL table -> nodes -> stages -> replay strip -> verdict tabs)`, `OCEL 2.0 event log`, `Naive sequential and naive split baselines` to the rest of the system?**
  _56 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Frontend Calc Self-Check` be split into smaller, more focused modules?**
  _Cohesion score 0.06918918918918919 - nodes in this community are weakly interconnected._
- **Why does `load_policy()` connect `Ordering Benchmark Tests` to `Benchmark Case Generator`, `Run Case and Shapley Stand-in`, `Confluence Checker Tests`, `Replay Unit Tests`, `Case Limits`, `Ordering Rule Schema`, `Correction Functions`, `Policy Rules`, `Multi-Edit Propagation`, `Loss and Compliant State`, `Policy Domain Corrections`?**
  _High betweenness centrality (0.015) - this node is a cross-community bridge._
- **Are the 4 inferred relationships involving `load_benchmark_case()` (e.g. with `checked()` and `test_matches_recompute_chain_on_every_benchmark_case()`) actually correct?**
  _`load_benchmark_case()` has 4 INFERRED edges - model-reasoned connections that need verification._
- **Should `Benchmark Case Generator` be split into smaller, more focused modules?**
  _Cohesion score 0.07039573820395738 - nodes in this community are weakly interconnected._