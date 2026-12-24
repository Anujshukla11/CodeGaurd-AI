"""Unit and Git-repo integration tests for architecture_intelligence (`T-020`)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from git import Actor, Repo
import pytest

from architecture_intelligence import (
    analyze_change_impact,
    build_architecture_graph,
    compute_component_metrics,
    estimate_change_risk,
    estimate_component_risk,
    estimate_propagation_risk,
    summarize_architecture_metrics,
)
from repository_analyzer.ast_parser import parse_java_source


def _sample_auth_files():
    return [
        parse_java_source(
            """package com.app.auth;
public class TokenValidator {
    public boolean verify(String token) {
        if (token == null || token.isEmpty()) return false;
        return checkFormat(token);
    }
    public boolean verify(String token, boolean strict) {
        return strict ? verify(token) : token != null;
    }
    private boolean checkFormat(String token) {
        return token.startsWith("jwt.");
    }
}
""",
            "src/main/java/com/app/auth/TokenValidator.java",
        ),
        parse_java_source(
            """package com.app.auth;
public class AuthService {
    private final TokenValidator validator;
    public AuthService(TokenValidator validator) { this.validator = validator; }
    public boolean authenticate(String token) { return this.validator.verify(token); }
    public void standaloneAudit() {}
}
""",
            "src/main/java/com/app/auth/AuthService.java",
        ),
        parse_java_source(
            """package com.app.auth;
public class OtherVerifier {
    public boolean verify(String token) { return false; }
}
""",
            "src/main/java/com/app/auth/OtherVerifier.java",
        ),
        parse_java_source(
            """package com.app.api;
import com.app.auth.AuthService;
public class LoginController {
    private AuthService authService;
    public boolean login(String token) { return authService.authenticate(token); }
}
""",
            "src/main/java/com/app/api/LoginController.java",
        ),
        parse_java_source(
            """package com.app.web;
import com.app.api.LoginController;
public class ApiGateway {
    private LoginController controller;
    public boolean route(String token) { return this.controller.login(token); }
}
""",
            "src/main/java/com/app/web/ApiGateway.java",
        ),
        parse_java_source(
            """package com.app.web;
import com.app.auth.AuthService;
import org.junit.jupiter.api.Test;
public class AuthServiceTest {
    private AuthService service;
    @Test void testAuth() { this.service.authenticate("jwt.ok"); }
}
""",
            "src/test/java/com/app/web/AuthServiceTest.java",
        ),
        parse_java_source(
            """package com.app.web;
import com.app.web.ApiGateway;
import org.junit.jupiter.api.Test;
public class ApiGatewayTest {
    private ApiGateway gateway;
    @Test void testRoute() { this.gateway.route("jwt.ok"); }
}
""",
            "src/test/java/com/app/web/ApiGatewayTest.java",
        ),
    ]


def test_layered_graph_method_calls_ambiguity_and_configurable_hops() -> None:
    arch = build_architecture_graph(_sample_auth_files())

    # 1. `this.validator.verify(token)` hits overloaded TokenValidator.verify -> honest ambiguity
    mcg = arch.method_call_graph
    auth_src = "com.app.auth.AuthService.authenticate(String)"
    v1 = "com.app.auth.TokenValidator.verify(String)"
    v2 = "com.app.auth.TokenValidator.verify(String,boolean)"
    assert mcg.has_edge(auth_src, v1)
    assert mcg.has_edge(auth_src, v2)
    assert mcg[auth_src][v1]["resolution_kind"] == "this_field"
    assert mcg[auth_src][v1]["ambiguous_overload"] is True
    assert mcg[auth_src][v1]["provenance"] == "inferred_heuristic"

    # Unambiguous `this.authService.authenticate` stays syntax_direct and never hits OtherVerifier
    login_m = "com.app.api.LoginController.login(String)"
    assert mcg[login_m][auth_src]["provenance"] == "syntax_direct"
    assert mcg[login_m][auth_src]["ambiguous_overload"] is False
    assert not arch.class_graph.has_edge("com.app.auth.AuthService", "com.app.auth.OtherVerifier")

    # 2. Package graph contains only prod->prod cross-package edges
    assert arch.package_graph.has_edge("com.app.api", "com.app.auth")
    assert arch.package_graph.has_edge("com.app.web", "com.app.api")
    assert arch.package_graph.nodes["com.app.web"]["prod_class_count"] == 1  # tests excluded

    # 3. Configurable max_hops across 1, 2, 3, 4 (never hard-coded to 2)
    hops_1 = analyze_change_impact(arch, {"com.app.auth.TokenValidator"}, max_hops=1)
    hops_2 = analyze_change_impact(arch, {"com.app.auth.TokenValidator"}, max_hops=2)
    hops_3 = analyze_change_impact(arch, {"com.app.auth.TokenValidator"}, max_hops=3)
    hops_4 = analyze_change_impact(arch, {"com.app.auth.TokenValidator"}, max_hops=4)

    assert set(hops_1.impacted_nodes) == {"com.app.auth.TokenValidator", "com.app.auth.AuthService"}
    assert "com.app.api.LoginController" in hops_2.impacted_nodes
    assert "com.app.web.AuthServiceTest" in hops_2.impacted_nodes
    assert "com.app.web.ApiGateway" not in hops_2.impacted_nodes
    assert "com.app.web.ApiGateway" in hops_3.impacted_nodes
    assert "com.app.web.ApiGatewayTest" not in hops_3.impacted_nodes
    assert "com.app.web.ApiGatewayTest" in hops_4.impacted_nodes

    # Exact provenance path preserved
    gw_node = hops_3.impacted_nodes["com.app.web.ApiGateway"]
    assert gw_node.path == (
        "com.app.auth.TokenValidator",
        "com.app.auth.AuthService",
        "com.app.api.LoginController",
        "com.app.web.ApiGateway",
    )
    assert gw_node.impact_tier == "indirect_dependent"
    assert hops_4.stage1_candidate_tests == (
        "com.app.web.AuthServiceTest",
        "com.app.web.ApiGatewayTest",
    )

    with pytest.raises(ValueError):
        analyze_change_impact(arch, {"com.app.auth.TokenValidator"}, max_hops=-1)


def test_component_metrics_exclude_tests_and_label_call_cohesion_proxy() -> None:
    arch = build_architecture_graph(_sample_auth_files())
    metrics = compute_component_metrics(arch)

    # AuthService is depended on by LoginController (prod) and AuthServiceTest (test).
    # Production Ca must be 1 (NOT 2), proving tests do not distort architecture coupling!
    auth_m = metrics["com.app.auth.AuthService"]
    assert auth_m.afferent_coupling == 1
    assert auth_m.efferent_coupling == 1
    assert auth_m.instability == 0.5
    assert auth_m.has_direct_test_link is True
    assert auth_m.linked_test_count == 1
    # AuthService has 2 non-constructor methods (`authenticate`, `standaloneAudit`) with 0 internal calls -> cohesion 0.0
    assert auth_m.call_cohesion_proxy == 0.0

    # TokenValidator has 3 connected non-constructor methods (`verify(String)` -> `checkFormat`, `verify(String,boolean)` -> `verify(String)`) -> cohesion 1.0
    tv_m = metrics["com.app.auth.TokenValidator"]
    assert tv_m.call_cohesion_proxy == 1.0
    assert tv_m.max_complexity >= 3
    assert tv_m.has_direct_test_link is False

    # OtherVerifier is isolated -> instability is None (not misleading 0.0)
    assert metrics["com.app.auth.OtherVerifier"].instability is None
    assert metrics["com.app.web.AuthServiceTest"].instability is None

    summary = summarize_architecture_metrics(arch, metrics)
    assert summary["num_prod_classes"] == 5
    assert summary["num_test_classes"] == 2


def test_co_change_layer_stays_separate_and_enforces_cutoff_ts(tmp_path: Path) -> None:
    repo = Repo.init(tmp_path)
    author = Actor("Dev", "dev@example.com")

    f_a = tmp_path / "src/main/java/com/x/Alpha.java"
    f_b = tmp_path / "src/main/java/com/x/Beta.java"
    f_c = tmp_path / "src/main/java/com/x/Gamma.java"
    for p in (f_a, f_b, f_c):
        p.parent.mkdir(parents=True, exist_ok=True)

    def commit_at(ts: int, msg: str, rels: list[str]) -> None:
        dt = datetime.fromtimestamp(ts, tz=timezone.utc)
        repo.index.add(rels)
        repo.index.commit(msg, author=author, committer=author, author_date=dt, commit_date=dt)

    f_a.write_text("package com.x;\npublic class Alpha { int v = 1; }\n", encoding="utf-8")
    f_b.write_text("package com.x;\npublic class Beta { int v = 1; }\n", encoding="utf-8")
    f_c.write_text("package com.x;\npublic class Gamma { int v = 1; }\n", encoding="utf-8")
    commit_at(1000, "init", ["src/main/java/com/x/Alpha.java", "src/main/java/com/x/Beta.java", "src/main/java/com/x/Gamma.java"])

    # Two past commits touching Alpha & Beta together (< cutoff 5000)
    f_a.write_text("package com.x;\npublic class Alpha { int v = 2; }\n", encoding="utf-8")
    f_b.write_text("package com.x;\npublic class Beta { int v = 2; }\n", encoding="utf-8")
    commit_at(2000, "co1", ["src/main/java/com/x/Alpha.java", "src/main/java/com/x/Beta.java"])

    f_a.write_text("package com.x;\npublic class Alpha { int v = 3; }\n", encoding="utf-8")
    f_b.write_text("package com.x;\npublic class Beta { int v = 3; }\n", encoding="utf-8")
    commit_at(3000, "co2", ["src/main/java/com/x/Alpha.java", "src/main/java/com/x/Beta.java"])

    # Two future commits touching Alpha & Gamma (>= cutoff 5000) — must be excluded!
    f_a.write_text("package com.x;\npublic class Alpha { int v = 4; }\n", encoding="utf-8")
    f_c.write_text("package com.x;\npublic class Gamma { int v = 4; }\n", encoding="utf-8")
    commit_at(5000, "future1", ["src/main/java/com/x/Alpha.java", "src/main/java/com/x/Gamma.java"])

    f_a.write_text("package com.x;\npublic class Alpha { int v = 5; }\n", encoding="utf-8")
    f_c.write_text("package com.x;\npublic class Gamma { int v = 5; }\n", encoding="utf-8")
    commit_at(6000, "future2", ["src/main/java/com/x/Alpha.java", "src/main/java/com/x/Gamma.java"])

    parsed = [
        parse_java_source(p.read_text(encoding="utf-8"), str(p.relative_to(tmp_path)))
        for p in (f_a, f_b, f_c)
    ]
    arch = build_architecture_graph(
        parsed,
        repo_path=tmp_path,
        cutoff_ts=5000,
        min_co_change_count=2,
        max_files_per_commit=2,  # also skips the 3-file init commit as bulk
    )

    assert arch.co_change_stats["commits_skipped_future"] == 2
    assert arch.co_change_stats["commits_skipped_bulk"] == 1
    assert arch.co_change_stats["commits_used"] == 2

    # Separate co_change_graph has Alpha-Beta, NOT Alpha-Gamma (future leaked!)
    assert arch.co_change_graph.has_edge("com.x.Alpha", "com.x.Beta")
    assert arch.co_change_graph["com.x.Alpha"]["com.x.Beta"]["provenance"] == "historical_cochange"
    assert not arch.co_change_graph.has_edge("com.x.Alpha", "com.x.Gamma")

    # Structural class_graph MUST contain zero co-change edges
    assert not arch.class_graph.has_edge("com.x.Alpha", "com.x.Beta")

    report = analyze_change_impact(arch, {"com.x.Alpha"}, max_hops=2)
    assert set(report.impacted_nodes) == {"com.x.Alpha"}
    assert [c.qualified_name for c in report.co_change_candidates] == ["com.x.Beta"]


def test_three_distinct_risk_models_report_separate_signals_and_missing_inputs() -> None:
    arch = build_architecture_graph(_sample_auth_files())
    metrics = compute_component_metrics(arch)
    impact = analyze_change_impact(arch, {"com.app.auth.TokenValidator"}, max_hops=2)

    comp_risk = estimate_component_risk(metrics["com.app.auth.TokenValidator"])
    chg_risk = estimate_change_risk(
        lines_added=40,
        lines_deleted=10,
        touched_methods_count=2,
        max_touched_complexity=4,
        touched_contract_surface=True,
    )
    prop_risk = estimate_propagation_risk(impact, metrics)

    # Distinct types and honest missing-input disclosures
    assert type(comp_risk) is not type(chg_risk)
    assert type(chg_risk) is not type(prop_risk)
    assert "historical_defect_rate" in comp_risk.missing_inputs
    assert "line_coverage" in comp_risk.missing_inputs
    assert "external_model_prob" in chg_risk.missing_inputs
    assert chg_risk.source == "heuristic_signals"
    assert "historical_co_change_edges" in prop_risk.missing_inputs

    # Supplying external calibrated R(c) overrides heuristic ChangeRisk transparently
    chg_ml = estimate_change_risk(lines_added=40, external_model_prob=0.62)
    assert chg_ml.score == 0.62
    assert chg_ml.source == "external_model_probability"
    assert chg_ml.missing_inputs == ()

    # All three scores bounded cleanly in [0, 1]
    assert 0.0 <= comp_risk.score <= 1.0
    assert 0.0 <= chg_risk.score <= 1.0
    assert 0.0 <= prop_risk.score <= 1.0


def test_reverse_impact_never_bridges_through_test_nodes_into_production() -> None:
    from repository_analyzer.dependency_graph import compute_impact_distances

    files = [
        parse_java_source(
            "package com.app.svc;\npublic class ProdA { public void core() {} }\n",
            "src/main/java/com/app/svc/ProdA.java",
        ),
        parse_java_source(
            "package com.app.web;\n"
            "import com.app.svc.ProdA;\n"
            "public class ProdDependent {\n"
            "  private ProdA prodA;\n"
            "  public void run() { prodA.core(); }\n"
            "}\n",
            "src/main/java/com/app/web/ProdDependent.java",
        ),
        parse_java_source(
            "package com.app.api;\n"
            "import com.app.web.ProdDependent;\n"
            "public class ProdHop2 {\n"
            "  private ProdDependent dep;\n"
            "  public void serve() { dep.run(); }\n"
            "}\n",
            "src/main/java/com/app/api/ProdHop2.java",
        ),
        parse_java_source(
            "package com.app.web;\n"
            "import com.app.svc.ProdA;\n"
            "import org.junit.jupiter.api.Test;\n"
            "public class TestX {\n"
            "  private ProdA prodA;\n"
            "  public void helperBridge() {}\n"
            "  @Test void verify() { prodA.core(); }\n"
            "}\n",
            "src/test/java/com/app/web/TestX.java",
        ),
        parse_java_source(
            "package com.app.web;\n"
            "public class ProdB {\n"
            "  public void unrelated() { helperBridge(); }\n"
            "}\n",
            "src/main/java/com/app/web/ProdB.java",
        ),
    ]
    arch = build_architecture_graph(files)
    assert arch.class_graph.has_edge("com.app.web.ProdB", "com.app.web.TestX")
    assert arch.class_graph["com.app.web.ProdB"]["com.app.web.TestX"]["provenance"] == "inferred_heuristic"

    report = analyze_change_impact(
        arch,
        changed_classes={"com.app.svc.ProdA"},
        changed_methods={"com.app.svc.ProdA.core()"},
        max_hops=3,
        include_inferred=True,
    )
    assert "com.app.web.ProdB" not in report.impacted_nodes
    assert "com.app.web.TestX" in report.impacted_nodes
    assert "com.app.web.TestX" in report.stage1_candidate_tests
    assert report.impacted_nodes["com.app.web.ProdDependent"].distance == 1
    assert report.impacted_nodes["com.app.api.ProdHop2"].distance == 2
    assert not any(k.startswith("com.app.web.ProdB.") for k in report.impacted_method_keys)

    dists = compute_impact_distances(arch.class_graph, {"com.app.svc.ProdA"}, max_hops=3, include_inferred_edges=True)
    assert "com.app.web.TestX" in dists
    assert "com.app.web.ProdB" not in dists
    assert dists["com.app.api.ProdHop2"] == 2


