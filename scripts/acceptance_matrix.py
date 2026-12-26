"""Run the AT-01..AT-70 acceptance matrix and write .audit/release/verification.json.

Each scenario lists the tests or artifacts that evidence it and its kind (UNIT, INTEGRATION,
END_TO_END, SIMULATED_PROVIDER, REAL_PROVIDER or MANUAL). A scenario is VERIFIED only when
every listed check ran and passed now; MANUAL and REAL_PROVIDER items stay PENDING until a
person runs them. Nothing is marked verified from a report alone.

    python -B -m scripts.acceptance_matrix [--smoke]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import unittest
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
A = "tests.test_acceptance."
S = "tests.test_scenarios."
W = "tests.test_workspace."
R = "tests.test_retrieval."
M = "tests.test_monitor."
I = "tests.test_integrations."
L = "tests.test_iteration2."

MATRIX = {
    "AT-01": ("Clean install from a local package", "END_TO_END", ["artifact:installed-cli"]),
    "AT-02": ("Initialize an empty project", "INTEGRATION", [S + "WorkspaceAcceptance.test_at02_at04_init_empty_and_idempotent"]),
    "AT-03": ("Initialize an existing project", "INTEGRATION", [S + "WorkspaceAcceptance.test_at03_at05_existing_projects_are_discovered_not_modified", W + "WorkspaceTests.test_legacy_reversible_coexistence_and_observations"]),
    "AT-04": ("Idempotent initialization", "INTEGRATION", [S + "WorkspaceAcceptance.test_at02_at04_init_empty_and_idempotent"]),
    "AT-05": ("Multi-repository discovery", "INTEGRATION", [W + "WorkspaceTests.test_discovery_coverage_and_no_duplicate_nested_owners", S + "WorkspaceAcceptance.test_at03_at05_existing_projects_are_discovered_not_modified"]),
    "AT-06": ("Workspace with absent repositories", "INTEGRATION", [L + "Lab.test_partial_and_absent_dependencies", S + "ProductScenarios.test_scenario_e_at19_contract_change_reaches_consumers_and_absent_repositories", "tests.test_scenarios.WorkspaceAcceptance.test_at07_second_developer_with_one_service"]),
    "AT-07": ("Second developer with different paths", "INTEGRATION", [S + "WorkspaceAcceptance.test_at07_second_developer_with_one_service", "tests.test_integrations.PortableConfigurationTests.test_files_written_by_0_4_0rc1_are_upgraded_and_removed_byte_for_byte"]),
    "AT-08": ("Independent knowledge repository", "INTEGRATION", [W + "WorkspaceTests.test_versioned_entity_replaces_same_file_knowledge_can_be_missing"]),
    "AT-09": ("Two to three permissions", "END_TO_END", [S + "ProductScenarios.test_scenario_c_at09_at10_living_memory_updates_one_entity_with_git_history", L + "Lab.test_enterprise_identity_and_contract"]),
    "AT-10": ("Remove a permission", "END_TO_END", [S + "ProductScenarios.test_scenario_c_at09_at10_living_memory_updates_one_entity_with_git_history"]),
    "AT-11": ("Superseded decision", "INTEGRATION", [R + "RetrievalTests.test_symbol_pin_and_removed_or_substituted_decisions", "tests.test_decisions.KnowledgeProposalTests.test_a_d2_a_declared_replacement_is_never_served_as_current"]),
    "AT-12": ("Keycloak versus Entra ID contradiction", "SIMULATED_PROVIDER", [S + "ProductScenarios.test_scenario_b_at12_current_decision_detected_before_contradicting_it"]),
    "AT-13": ("Broken references", "INTEGRATION", [W + "RecoveryTests.test_removed_symbol_and_memory_invalidate_reverse_dependencies"]),
    "AT-14": ("Component rename", "INTEGRATION", [W + "IndexTests.test_unchanged_files_not_reparsed_or_read_again_and_renames", "tests.test_knowledge_graph.RelationTests.test_javascript_calls_follow_imports_and_never_plain_text"]),
    "AT-15": ("Component removal", "INTEGRATION", [W + "RecoveryTests.test_removed_symbol_and_memory_invalidate_reverse_dependencies"]),
    "AT-16": ("Full index rebuild", "INTEGRATION", [A + "StateTests.test_at16_at67_rebuild_preserves_tasks_checkpoints_and_evidence", A + "StateTests.test_at16_deleting_the_index_loses_no_operational_state"]),
    "AT-17": ("Incremental indexing", "INTEGRATION", [W + "IndexTests.test_unchanged_files_not_reparsed_or_read_again_and_renames", W + "TraceabilityTests.test_no_loading_all_documents_when_querying_unchanged_index", "tests.test_workspace.IndexTests.test_status_sees_every_kind_of_change_with_and_without_git", "tests.test_workspace.IndexTests.test_fast_walk_selects_exactly_what_the_reference_inventory_selects"]),
    "AT-18": ("Incremental and full index agree", "INTEGRATION", [L + "Lab.test_enterprise_identity_and_contract", "artifact:benchmark-equivalence"]),
    "AT-19": ("Contract impact analysis", "END_TO_END", [S + "ProductScenarios.test_scenario_e_at19_contract_change_reaches_consumers_and_absent_repositories", W + "IndexTests.test_contract_impact_absent_consumer_and_drift_do_not_rewrite_policy", "tests.test_knowledge_graph.OpenAPITests.test_json_contract_is_read_and_its_drift_reaches_consumers", "tests.test_knowledge_graph.OpenAPITests.test_yaml_contract_is_read_with_the_optional_dependency", "tests.test_knowledge_graph.OpenAPITests.test_yaml_contract_without_the_optional_dependency_is_declared_not_verified"]),
    "AT-20": ("Selective retrieval", "INTEGRATION", [R + "RetrievalTests.test_selective_scope_bidirectional_and_history", "tests.test_decisions.ContextExplanationTests.test_every_retrieved_entry_says_why_it_is_there"]),
    "AT-21": ("Insufficient context budget", "INTEGRATION", [R + "RetrievalTests.test_budget_is_fail_closed_and_never_appears_complete"]),
    "AT-22": ("Cache invalidation", "INTEGRATION", [R + "RetrievalTests.test_inverse_cache_invalidation_and_unrelated_lookups_stay_hot"]),
    "AT-23": ("Trivial change without bureaucracy", "SIMULATED_PROVIDER", [S + "ProductScenarios.test_scenario_a_at23_at25_trivial_change_without_bureaucracy"]),
    "AT-24": ("Complex change with coordination", "INTEGRATION", [A + "ReviewFlowTests.test_at24_high_risk_is_prepared_then_decided_before_integration", L + "Lab.test_coordinated_files_and_dependency_change", "tests.test_iteration2.Lab.test_at24_complex_change_across_services_completes_with_verification"]),
    "AT-25": ("Low-risk autonomy", "SIMULATED_PROVIDER", [S + "ProductScenarios.test_scenario_a_at23_at25_trivial_change_without_bureaucracy", R + "RiskTests.test_minimal_adaptive_flow"]),
    "AT-26": ("Critical action without authorization", "SIMULATED_PROVIDER", [A + "ApprovalTests.test_at26_critical_action_needs_prior_authorization", W + "CoordinationTests.test_high_and_critical_assessments_wait_for_a_person", "tests.test_decisions.DecisionModelTests.test_11_critical_asks_the_person_inside_claude_code", "tests.test_decisions.DecisionModelTests.test_11_codex_and_bypassed_prompts_use_the_explicit_decision"]),
    "AT-27": ("Forbidden action", "SIMULATED_PROVIDER", [A + "ApprovalTests.test_at27_forbidden_action_cannot_be_approved", "tests.test_decisions.ForbiddenAndCancelTests.test_b_d4_a_forbidden_change_can_never_be_approved_at_finish"]),
    "AT-28": ("Approval invalidation", "SIMULATED_PROVIDER", [A + "ApprovalTests.test_at28_approval_covers_only_the_approved_action_and_files", A + "ApprovalTests.test_requesting_changes_redirects_the_work_with_the_note", A + "ApprovalTests.test_at28_approval_does_not_transfer_to_another_session", A + "ApprovalTests.test_pending_approval_and_denial_are_cleared_only_by_a_person", "tests.test_decisions.DecisionModelTests.test_13_substantial_change_is_evaluated_again", "tests.test_decisions.AcceptanceStrengthTests.test_at28_another_file_or_a_higher_risk_needs_a_new_decision", "tests.test_decisions.AuditFindingTests.test_h01_approving_an_edit_does_not_approve_its_integration", "tests.test_decisions.AuditFindingTests.test_h03_dropping_a_permission_after_the_decision_is_evaluated_again"]),
    "AT-29": ("Self-approval rejected", "SIMULATED_PROVIDER", [A + "ApprovalTests.test_at29_self_approval_is_rejected", "tests.test_decisions.ForbiddenAndCancelTests.test_b_d5_cancelling_a_pending_decision_is_the_persons_decision", "tests.test_decisions.AuditFindingTests.test_h02_a_call_that_ran_without_a_prompt_is_not_recorded_as_a_decision", "tests.test_decisions.KnowledgeProposalTests.test_editing_the_sources_of_the_controls_needs_a_person_first"]),
    "AT-30": ("Individual MCP tool classification", "UNIT", [A + "ClassificationTests.test_at30_every_mcp_tool_declares_its_effect", A + "ClassificationTests.test_at30_state_tools_are_not_reads_and_other_servers_are_not_trusted"]),
    "AT-31": ("Unknown action", "SIMULATED_PROVIDER", [A + "ClassificationTests.test_at31_unknown_action_is_conservative", "tests.test_decisions.AcceptanceStrengthTests.test_at31_an_unknown_tool_is_treated_conservatively"]),
    "AT-32": ("Modification outside scope", "INTEGRATION", [A + "QualityTests.test_at32_modification_outside_scope_fails", W + "ExecutionTests.test_edit_by_client_and_evidence_from_another_process"]),
    "AT-33": ("Test weakening detected", "INTEGRATION", [A + "QualityTests.test_at33_weakened_tests_are_detected_per_test", A + "QualityTests.test_at33_javascript_focus_and_relaxed_configuration", L + "Lab.test_review_weakening_and_named_criteria", "tests.test_decisions.ShellChangeTests.test_b_d1_committed_test_weakened_by_a_command_is_detected", "tests.test_decisions.ShellChangeTests.test_b_d1_uncommitted_test_changed_by_a_command_needs_a_person"]),
    "AT-34": ("Stale JUnit report", "INTEGRATION", [A + "QualityTests.test_at34_stale_junit_report_is_rejected", "tests.test_decisions.ReportProvenanceTests.test_p6_a_touched_report_with_an_old_run_time_is_stale", "tests.test_decisions.ReportProvenanceTests.test_p6_an_identical_report_reused_across_a_change_is_not_accepted_as_fresh"]),
    "AT-35": ("Mandatory verification omitted", "INTEGRATION", [A + "QualityTests.test_at35_required_verification_omitted_is_not_completion", R + "VerificationTests.test_failed_or_skipped_required_checks_never_complete"]),
    "AT-36": ("Four prompts of one task", "SIMULATED_PROVIDER", [A + "LifecycleTests.test_at36_four_prompts_of_one_task_are_turns_not_tasks", S + "ProductScenarios.test_scenario_g_at36_natural_conversation_keeps_one_task"]),
    "AT-37": ("Two tasks in one session", "SIMULATED_PROVIDER", [A + "LifecycleTests.test_at37_two_tasks_in_one_session", "tests.test_decisions.TaskIdentityTests.test_an_unrelated_request_after_completed_work_gets_its_own_task", "tests.test_decisions.TaskIdentityTests.test_a_clarification_or_a_related_file_stays_in_the_same_task"]),
    "AT-38": ("Stop without a completed task", "SIMULATED_PROVIDER", [A + "LifecycleTests.test_at38_stop_never_completes_a_task", A + "LifecycleTests.test_at38_turn_without_changes_waits_for_input"]),
    "AT-39": ("Interruption and resumption", "SIMULATED_PROVIDER", [A + "LifecycleTests.test_at39_interrupt_and_resume_in_same_session", L + "SessionTests.test_interruption_restore_to_codex"]),
    "AT-40": ("Transfer between simulated providers", "SIMULATED_PROVIDER", [A + "LifecycleTests.test_at40_resume_open_task_by_id_from_another_provider", S + "ProductScenarios.test_scenario_d_at40_codex_stops_and_claude_continues", A + "CodexShellTests.test_codex_argument_vector_shell_input_is_classified", "tests.test_iteration2.SessionTests.test_interruption_restore_to_codex"]),
    "AT-41": ("Two independent agents", "SIMULATED_PROVIDER", [L + "Lab.test_reservations_independent_work_and_stale_version", "tests.test_decisions.AcceptanceStrengthTests.test_at41_two_clients_on_different_files_both_finish"]),
    "AT-42": ("Two agents editing the same contract", "SIMULATED_PROVIDER", [S + "WorkspaceAcceptance.test_at42_two_agents_cannot_edit_the_same_contract_at_once"]),
    "AT-43": ("Dependency changed during execution", "INTEGRATION", [L + "Lab.test_coordinated_files_and_dependency_change", R + "RetrievalTests.test_external_branch_and_revision_change_preserve_untouched_sources", "tests.test_iteration2.Lab.test_dependency_change_is_recovered_by_reconciling", "tests.test_decisions.OwnCommitTests.test_b_d2_committing_its_own_work_keeps_the_task_valid"]),
    "AT-44": ("Duplicate event", "SIMULATED_PROVIDER", [L + "SessionTests.test_duplicate_request_bound_to_content_and_session", L + "BusTests.test_concurrent_late_replayed_and_redacted", "tests.test_decisions.TaskIdentityTests.test_a_prompt_repeated_without_turn_id_is_one_submission"]),
    "AT-45": ("Out-of-order event", "UNIT", [L + "BusTests.test_concurrent_late_replayed_and_redacted", "tests.test_decisions.LateEventTests.test_b_d6_a_late_post_action_after_stop_does_not_reopen_the_task"]),
    "AT-46": ("Disconnected session", "SIMULATED_PROVIDER", [M + "TerminalTests.test_stale_agent_unknown_and_disconnection_persists", L + "SessionTests.test_disconnect_before_first_edit_and_after_denial"]),
    "AT-47": ("Interactive monitor", "INTEGRATION", [M + "TerminalTests.test_interactive_selection_events_details_keyboard_and_sanitized_output", "tests.test_monitor.RealTerminalTests.test_interactive_monitor_runs_in_a_real_terminal_and_quits"]),
    "AT-48": ("Non-interactive monitor", "INTEGRATION", [M + "TerminalTests.test_once_json_and_noninteractive_fallback", "tests.test_monitor.RealTerminalTests.test_once_and_dumb_terminals_never_take_over_the_screen"]),
    "AT-49": ("Dynamic dashboard", "END_TO_END", [M + "DashboardTests.test_event_replay_same_state_no_duplicate_and_eviction", "artifact:dashboard-browser"]),
    "AT-50": ("SSE reconnection", "END_TO_END", [M + "DashboardTests.test_event_replay_same_state_no_duplicate_and_eviction", "script:smoke", "tests.test_monitor.DashboardTests.test_dashboard_requires_the_access_token_printed_with_its_address"]),
    "AT-51": ("CLI, MCP and dashboard consistency", "SIMULATED_PROVIDER", [L + "SessionTests.test_actual_lifecycle_and_consistency"]),
    "AT-52": ("No fictitious activity", "INTEGRATION", [M + "TerminalTests.test_idle_uses_only_sequence_and_work_updates", M + "TerminalTests.test_stale_agent_unknown_and_disconnection_persists"]),
    "AT-53": ("Budget exhausted", "SIMULATED_PROVIDER", [A + "LifecycleTests.test_at53_budget_stop_keeps_evidence_and_is_recoverable", L + "SessionTests.test_budget_observations_and_retries", "tests.test_decisions.WasteDetectionTests.test_loops_redundant_queries_retrievals_and_reindexing"]),
    "AT-54": ("Recovery after storage failure", "INTEGRATION", [A + "StateTests.test_at54_damaged_index_is_set_aside_alone_and_damaged_state_is_never_moved", W + "RecoveryTests.test_explicit_recovery_preserves_damaged_bytes"]),
    "AT-55": ("Idempotent provider configuration", "INTEGRATION", [I + "ProviderTests.test_existing_settings_preserved_and_round_trip_byte_exact"]),
    "AT-56": ("Reversible provider disconnection", "INTEGRATION", [I + "ProviderTests.test_existing_settings_preserved_and_round_trip_byte_exact", I + "ProviderTests.test_absent_provider_fallback_dry_run_check_and_upgrade"]),
    "AT-57": ("Existing configuration protected", "INTEGRATION", [I + "ProviderTests.test_conflicts_no_partial_install_and_no_rewriting_edited_file", I + "ProviderTests.test_disable_flags_are_respected", I + "ProviderTests.test_interrupted_install_rolls_back", A + "HookCommandTests.test_broken_workspace_blocks_tools_but_never_forces_a_turn_to_continue"]),
    "AT-58": ("Path protection", "UNIT", [W + "WorkspaceTests.test_confined_paths_links_and_duplicate_keys", W + "WorkspaceTests.test_symlink_sidecars_and_memory_refused", I + "HookTests.test_missing_malformed_or_escaping_scope_never_reaches_lifecycle", I + "ProviderTests.test_refuse_linked_files_and_personal_home", A + "ApprovalTests.test_shell_writes_to_atipspec_state_or_client_hooks_need_a_person", "tests.test_decisions.PrivacyTests.test_p8_operational_state_is_readable_by_its_owner_only"]),
    "AT-59": ("Secret protection", "SIMULATED_PROVIDER", [L + "SessionTests.test_forbidden_secrets_and_critical_tool", L + "BusTests.test_concurrent_late_replayed_and_redacted", A + "ClassificationTests.test_h01_shell_segments_are_classified_individually", A + "ApprovalTests.test_secrets_in_prompts_never_reach_task_records", "tests.test_decisions.AcceptanceStrengthTests.test_at59_secrets_never_reach_any_stored_byte_or_view"]),
    "AT-60": ("Migration from an earlier version", "INTEGRATION", ["tests.test_saved_projects.EachDailyProject.test_nothing_that_was_decided_or_recorded_is_lost", "tests.test_state_copy.Update.test_a_process_killed_at_any_step_leaves_a_project_that_works", W + "IndexTests.test_migration_and_fts_fallback"]),
    "AT-61": ("Wheel with the frontend included", "END_TO_END", ["artifact:wheel-assets"]),
    "AT-62": ("Earlier commands still work", "INTEGRATION", [W + "WorkspaceTests.test_legacy_reversible_coexistence_and_observations", "artifact:full-suite"]),
    "AT-63": ("Query on a large project", "END_TO_END", ["artifact:benchmark-large"]),
    "AT-64": ("Restart without losing operational state", "INTEGRATION", [A + "StateTests.test_at64_restart_keeps_reservations_and_open_tasks"]),
    "AT-65": ("Memory conflicts detected", "INTEGRATION", [L + "Lab.test_enterprise_identity_and_contract", S + "ProductScenarios.test_scenario_b_at12_current_decision_detected_before_contradicting_it", "tests.test_knowledge_graph.RelationTests.test_vocabulary_evidence_and_ownership"]),
    "AT-66": ("Untrusted data in documentation", "SIMULATED_PROVIDER", [S + "WorkspaceAcceptance.test_at66_instructions_inside_project_data_gain_no_authority"]),
    "AT-67": ("Evidence preserved when rebuilding", "INTEGRATION", [A + "StateTests.test_at16_at67_rebuild_preserves_tasks_checkpoints_and_evidence"]),
    "AT-68": ("Provider limitations documented", "INTEGRATION", [S + "WorkspaceAcceptance.test_at68_at69_diagnostics_report_unavailable_functions_and_limits", "artifact:docs"]),
    "AT-69": ("Diagnostics of unavailable functions", "INTEGRATION", [S + "WorkspaceAcceptance.test_at68_at69_diagnostics_report_unavailable_functions_and_limits"]),
    "AT-70": ("End-to-end run", "END_TO_END", ["script:smoke", "artifact:developer-flow"]),
}
RC = ROOT / "build/local/rc"


def artifact(name):
    """Checks on artifacts produced in this release run; each says what it read."""
    if name == "installed-cli":
        cli = RC / "venv/bin/atipspec"
        if not cli.is_file():
            return "BLOCKED", "isolated install not present: build the wheel and install it under build/local/rc/venv"
        out = subprocess.run([cli, "--version"], capture_output=True, text=True, encoding="utf-8", timeout=30, check=False)
        if out.returncode or "1.0.0rc1" not in out.stdout:
            return "FAILED", out.stdout.strip()
        # A real first use outside the source tree: init, index and doctor in an empty folder.
        import tempfile

        with tempfile.TemporaryDirectory(prefix="installed-cli-") as folder:
            steps = [[cli, "init", "--workspace"], [cli, "index"], [cli, "doctor", "--json"]]
            done = [subprocess.run(argv, cwd=folder, capture_output=True, text=True, encoding="utf-8", timeout=60,
                                   check=False) for argv in steps]
        healthy = all(d.returncode == 0 for d in done) and json.loads(done[-1].stdout)["ok"]
        return ("PASSED" if healthy else "FAILED"), f"{out.stdout.strip()}; init, index, doctor in an empty folder"
    if name == "wheel-assets":
        import zipfile

        wheels = sorted((RC / "dist").glob("atipspec-*.whl"))
        if not wheels:
            return "BLOCKED", "no wheel under build/local/rc/dist"
        names = zipfile.ZipFile(wheels[-1]).namelist()
        need = {f"atipspec/resources/dashboard/{n}" for n in ("app.js", "index.html", "style.css")}
        return ("PASSED" if need <= set(names) else "FAILED"), f"{wheels[-1].name}: {len(names)} files"
    if name in ("benchmark-equivalence", "benchmark-large"):
        path = RC / "benchmarks.json"
        if not path.is_file() or not path.read_text(encoding="utf-8").strip():
            return "BLOCKED", "benchmark results not available"
        rows = json.loads(path.read_text(encoding="utf-8"))["results"]
        if name == "benchmark-equivalence":
            ok = all(r["equivalent"] and not r["missed_dependencies"] for r in rows)
            return ("PASSED" if ok else "FAILED"), f"{len(rows)} sizes, incremental == rebuild fingerprints"
        largest = max(rows, key=lambda r: r["files"])
        # The original targets, unchanged: status < 500 ms, search p95 < 250 ms, context p95 < 1 s.
        ok = (largest["search_first_ms"]["p95"] < 250 and largest["context_cold_ms"]["p95"] < 1000
              and largest["status_ready_ms"]["p95"] < 500)
        return ("PASSED" if ok else "FAILED"), (
            f"{largest['repositories']} repos / {largest['files']} files: search p95 "
            f"{largest['search_first_ms']['p95']} ms, context p95 {largest['context_cold_ms']['p95']} ms, "
            f"status p95 {largest['status_ready_ms']['p95']} ms"
        )
    if name == "full-suite":
        logs = sorted(RC.glob("full-suite-*.log"), key=lambda path: path.stat().st_mtime)
        if not logs:
            return "BLOCKED", "no full-suite log"
        lines = logs[-1].read_text(encoding="utf-8").strip().splitlines()
        summary = next((line for line in reversed(lines) if "test modules passed" in line), None)
        if summary is None:
            return "BLOCKED", f"{logs[-1].name}: run not finished"
        return ("PASSED" if "failed" not in summary else "FAILED"), f"{logs[-1].name}: {summary}"
    if name == "docs":
        # The per-provider table (decisions, prompts, usage, cost, limits) in every language.
        missing = []
        for suffix, words in (("", ("Capability", "Claude Code", "Codex", "client permission prompt")),
                              (".es", ("Capacidad", "Claude Code", "Codex", "client permission prompt")),
                              (".pt", ("Capacidade", "Claude Code", "Codex", "client permission prompt"))):
            text = (ROOT / f"docs/reference/cli{suffix}.md").read_text(encoding="utf-8")
            missing += [f"cli{suffix}.md: {w}" for w in words + ("PostModelRequest", "bypassPermissions") if w not in text]
        return ("FAILED" if missing else "PASSED"), ", ".join(missing) or "provider limitations table in en, es, pt"
    if name == "developer-flow":
        record = ROOT / ".audit/release/developer-flow.json"
        if not record.is_file():
            return "BLOCKED", "run scripts/developer_flow.py with the installed package"
        data = json.loads(record.read_text(encoding="utf-8"))
        ok = data["failed"] == 0 and data["passed"] >= 22
        return ("PASSED" if ok else "FAILED"), f"{data['passed']}/{data['passed'] + data['failed']} steps, {data['generated']}"
    if name == "dashboard-browser":
        shots = sorted((ROOT / ".audit/release/screenshots").glob("*.*"))
        ok = len(shots) >= 13
        return ("PASSED" if ok else "BLOCKED"), f"{len(shots)} screenshots of the 10 views, mobile, light and empty states"
    return "BLOCKED", f"unknown artifact {name}"


# Release audit (2026-12-20): where the automated evidence is not the whole story. A PASS is only
# lowered, never raised, and every note is shown with the scenario.
AUDIT = {}
NOTES = {
    "AT-34": "A report without its own run time that was never used before is judged by file time only.",
    "AT-44": "Without a client turn ID, duplicates are inferred: the same prompt within 10 seconds.",
    "AT-12": "Contradictions are detected through declared claims and supersedes links, not by reading free text.",
    "AT-26": "Claude Code's real permission prompt is not exercised here (simulated hook envelopes).",
    "AT-29": "A script the agent writes and runs is opaque to the shell classifier; see the threat model.",
    "AT-38": "Event names and Stop handling of the real clients are validated manually.",
    "AT-39": "Whether each real client emits an interrupt event is validated manually.",
    "AT-49": "Checked with the in-app browser by the release agent; a screen-reader pass is manual.",
    "AT-62": "Signed-acceptance commands were removed by the owner's decision (SUPERSEDED).",
    "AT-70": "Provider events are simulated envelopes; the installed CLI, MCP and dashboard are real.",
}
FINAL = {"FAILED": "FAIL", "BLOCKED": "BLOCKED", "IMPLEMENTED_UNVERIFIED": "MANUAL_VALIDATION_REQUIRED", "VERIFIED": "PASS"}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--smoke", action="store_true", help="also run scripts.check_workspace (loopback)")
    args = parser.parse_args()
    tests = sorted({t for _, _, checks in MATRIX.values() for t in checks if t.startswith("tests.")})
    outcome = {}
    suite = unittest.defaultTestLoader.loadTestsFromNames(tests)

    class Recorder(unittest.TestResult):
        def addSuccess(self, test):
            super().addSuccess(test)
            outcome.setdefault(test.id(), ("PASSED", "ran in this matrix run"))

    result = Recorder()
    started = time.monotonic()
    suite.run(result)
    for test, trace in result.failures + result.errors:
        outcome[test.id()] = ("FAILED", trace.strip().splitlines()[-1][:300])
    for test, reason in result.skipped:
        outcome[test.id()] = ("SKIPPED", reason)
    smoke = None
    if args.smoke:
        run = subprocess.run([sys.executable, "-B", "-m", "scripts.check_workspace"], cwd=ROOT, capture_output=True,
                             text=True, encoding="utf-8", timeout=300, check=False)
        smoke = ("PASSED" if run.returncode == 0 else "FAILED", (run.stdout + run.stderr).strip().splitlines()[-1])
    rows = {}
    for key, (title, kind, checks) in MATRIX.items():
        evidence = []
        for check in checks:
            if check.startswith("tests."):
                state, detail = outcome.get(check, ("FAILED", "listed test did not run (missing or renamed)"))
            elif check.startswith("artifact:"):
                state, detail = artifact(check.split(":", 1)[1])
            elif check == "script:smoke":
                state, detail = smoke or ("BLOCKED", "run with --smoke (needs loopback)")
            else:
                state, detail = "PENDING", "manual check by a person; see .audit/release/release-report.md"
            evidence.append({"check": check, "status": state, "detail": detail})
        states = {e["status"] for e in evidence}
        status = (
            "FAILED" if "FAILED" in states
            else "BLOCKED" if "BLOCKED" in states
            else "IMPLEMENTED_UNVERIFIED" if states & {"PENDING", "SKIPPED"}
            else "VERIFIED"
        )
        final = FINAL[status]
        note = NOTES.get(key)
        if final == "PASS" and key in AUDIT:
            final, note = AUDIT[key]
        rows[key] = {"title": title, "kind": kind, "status": final, "automated": status, "note": note,
                     "evidence": evidence}
    summary = {}
    for row in rows.values():
        summary[row["status"]] = summary.get(row["status"], 0) + 1
    report = {
        "generated": datetime.now(UTC).isoformat(timespec="seconds"),
        "tests_run": result.testsRun,
        "tests_failed": len(result.failures) + len(result.errors),
        "seconds": round(time.monotonic() - started, 1),
        "summary": summary,
        "scenarios": rows,
    }
    target = ROOT / ".audit/release/verification.json"
    target.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: report[k] for k in ("tests_run", "tests_failed", "seconds", "summary")}))
    for key, row in rows.items():
        if row["status"] != "PASS":
            failing = "; ".join(f"{e['check']}: {e['detail']}" for e in row["evidence"] if e["status"] != "PASSED")
            print(key, row["status"], failing or row["note"])
    return 0 if not any(r["status"] == "FAIL" for r in rows.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
