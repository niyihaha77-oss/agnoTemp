"""GitHub、Forgejo 和本机共用的定向用例。每组都可从仓库根单独运行。"""

# 关键覆盖只声明一次。分组可以扩大到整份文件或测试类，仍需包含这些用例。
REQUIRED = {
    "governance": ("tests.governance.test_boundaries",),
    "archive": (
        "tests.scaffold.test_template.TemplateTest.test_documented_zip_matches_project_folder_and_readme",
    ),
    "standalone": (
        "tests.scaffold.test_template.TemplateTest.test_standalone_copy_omits_local_data_and_rejects_overwrite",
    ),
    "platform": (
        "tests.scaffold.test_environment.EnvironmentTest.test_runtime_requirements_match_uv_lock",
        "tests.packaging.test_build.BuildTest.test_container_uses_nginx_upstream_with_local_env",
        "tests.scaffold.test_environment.EnvironmentTest.test_preflight_identifies_worktree_instructions_and_registry",
        "tests.integration.test_smoke.SmokeTest.test_unicode_catalog_paths_are_encoded_once_for_http",
    ),
    "current": ("tests.scaffold.test_delivery.DeliveryTest.test_current_project",),
    "handbook": ("tests.scaffold.test_handbook",),
    "registry": (
        "tests/test_http.py::test_empty_registry_serves_health_and_catalog",
        "tests/test_registry.py::test_one_definition_registers_json_native_and_stream",
        "tests/test_registry.py::test_project_catalog_matches_acceptance_ids",
    ),
    "protocols": (
        "tests/test_http.py::test_agui_checks_delivered_object",
        "tests/test_http.py::test_agui_delivers_the_normalized_object",
        "tests/test_http.py::test_local_aliases_across_protocols",
    ),
    "workbench": ("tests/agents.test.ts",),
}

CHECKS = {
    "governance": REQUIRED["governance"],
    "archive": (
        *REQUIRED["archive"],
        "tests.scaffold.test_template.TemplateTest.test_git_ignores_local_files_but_keeps_team_hooks",
        "tests.scaffold.test_template.TemplateTest.test_zip_preserves_resources_and_fixture_bytes",
    ),
    "standalone": (
        *REQUIRED["standalone"],
        "tests.scaffold.test_template.TemplateTest.test_service_setup_survives_edited_heading_and_folding",
    ),
    "platform": (
        *REQUIRED["platform"],
        "tests.evals.test_evaluation",
        "tests.scaffold.test_delivery.DeploymentFailureTest",
        "tests.scaffold.test_environment.EnvironmentTest.test_hooks_hint_checks_the_resolved_pre_commit_file",
        "tests.integration.test_smoke.SmokeTest.test_requires_matching_run_thread_and_message_even_without_response_header",
        "tests.integration.test_smoke.SmokeTest.test_slow_run_budget_applies_to_posts_only",
        "tests.integration.test_smoke.WorkflowSmokeTest",
        "tests.integration.test_smoke.PlatformTest",
        "tests.integration.test_migration",
        "tests.scaffold.test_environment.EnvironmentTest.test_nested_service_keeps_the_parent_hook_configuration",
    ),
    "current": REQUIRED["current"],
    "handbook": REQUIRED["handbook"],
}

PYTEST = {
    "registry": REQUIRED["registry"],
    "protocols": (
        "tests/test_agent.py",
        "tests/test_http.py::test_runtime_checks_the_serialized_object",
        "tests/test_http.py::test_agui_stream_has_deltas_and_typed_final_content",
        *REQUIRED["protocols"],
        "tests/test_http.py::test_agui_preserves_omitted_defaults",
        "tests/test_http.py::test_agui_normalizes_the_delivered_text",
        "tests/test_http.py::test_non_json_numbers_do_not_log_success",
    ),
    "runtime": (
        "tests/test_registry.py::test_registration_resolves_recursive_output_schemas",
        "tests/test_registry.py::test_unusable_routes_are_rejected",
        "tests/test_composition.py",
        "tests/test_harness.py",
        "tests/test_control.py",
        "tests/test_multipart.py",
        "tests/test_capabilities.py",
        "tests/test_observability.py",
        "tests/test_tracing.py",
    ),
}

WORKBENCH = (
    "tests/Workbench.test.tsx",
    "tests/stream.test.ts",
    *REQUIRED["workbench"],
    "tests/contracts.test.ts",
    "tests/proxy.test.ts",
)

GROUPS = {**CHECKS, **PYTEST, "workbench": WORKBENCH}
