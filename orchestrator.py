#!/usr/bin/env python3
"""
Spring → Quarkus Migration: Multi-Module Autonomous Orchestrator

Discovers all Spring Boot modules under a root directory, runs the full
migration pipeline for each one sequentially, and produces an aggregate
migration report — no human intervention required at any point.

Usage:
    python3 orchestrator.py \
      --projects-dir ./my-spring-apps \
      --output-dir   ./migration-runs \
      --root-context MIGRATION_ROOT_CONTEXT.md

    # Skip contract capture (no pre-built Spring JARs):
    python3 orchestrator.py \
      --projects-dir ./my-spring-apps \
      --output-dir   ./migration-runs \
      --skip-contracts

Requirements:
    pip install anthropic requests
    export ANTHROPIC_API_KEY=sk-ant-...
    Java 21+ on PATH (for contract capture and equivalence testing)
"""

import argparse
import json
import sys
import types
from datetime import datetime
from pathlib import Path

# ── Module discovery ──────────────────────────────────────────────────────────

def discover_modules(projects_dir: Path) -> list[dict]:
    """Scan for subdirectories containing a Spring Boot pom.xml.

    A directory is considered a Spring Boot module if it contains a pom.xml
    that includes the string "spring-boot-starter" (covers -web, -data-jpa,
    -parent, -actuator, etc.).

    Returns a list of dicts: [{name, path}, ...]
    """
    modules = []
    for pom in sorted(projects_dir.rglob("pom.xml")):
        # Skip nested target/ or .mvn/ dirs
        if any(part in {"target", ".mvn", ".git"} for part in pom.parts):
            continue
        try:
            content = pom.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        if "spring-boot-starter" not in content:
            continue
        module_dir = pom.parent
        # Use the directory name as the module name
        name = module_dir.name
        modules.append({"name": name, "path": module_dir})

    return modules


# ── Aggregate report ──────────────────────────────────────────────────────────

def _status_icon(status: str) -> str:
    return {"success": "✅ DONE", "failed": "❌ FAILED", "partial": "⚠️ PARTIAL"}.get(
        status, f"? {status}"
    )


def write_aggregate_report(results: list[dict], output_dir: Path) -> Path:
    """Write migration-report.md summarising all module outcomes."""
    report_path = output_dir / "migration-report.md"
    lines = [
        f"# Spring → Quarkus Migration Report\n",
        f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M')}\n",
        f"**Modules processed:** {len(results)}\n\n",
    ]

    # Summary table
    lines.append(
        "| Module | Status | Steps | Fix Cycles | Equivalence | Deferred STOPs |\n"
    )
    lines.append(
        "|--------|--------|-------|------------|-------------|----------------|\n"
    )
    for r in results:
        name      = r["module"]
        status    = _status_icon(r["status"])
        steps     = r.get("plan_steps", "—")
        cycles    = r.get("fix_cycles", "—")
        equiv     = r.get("equivalence", {})
        eq_str    = (
            f"{equiv['passed']}/{equiv['total']} ({equiv['pass_rate']})"
            if equiv.get("total", 0) > 0
            else "N/A"
        )
        deferred  = r.get("deferred_stops", [])
        stop_names = (
            ", ".join(d.get("category", d.get("source", "?")) for d in deferred)
            if deferred else "—"
        )
        lines.append(
            f"| {name} | {status} | {steps} | {cycles} | {eq_str} | {stop_names} |\n"
        )

    lines.append("\n")

    # Failures section
    failed = [r for r in results if r["status"] == "failed"]
    if failed:
        lines.append("## ❌ Failed Modules\n\n")
        for r in failed:
            lines.append(f"### {r['module']}\n")
            lines.append(f"**Error:** {r.get('error', 'unknown')}\n\n")

    # Deferred STOP signs section
    has_deferred = any(r.get("deferred_stops") for r in results)
    if has_deferred:
        lines.append("## ⚠️ Modules Needing Follow-Up\n\n")
        for r in results:
            deferred = r.get("deferred_stops", [])
            if not deferred:
                continue
            lines.append(f"### {r['module']}\n")
            for d in deferred:
                cat  = d.get("category", d.get("source", "unknown"))
                desc = d.get("description", "")
                lines.append(f"- **{cat}**: {desc}\n")
            output_module_dir = output_dir / r["module"]
            lines.append(
                f"\nSee: `{output_module_dir}/stops-deferred.md`\n\n"
            )

    # Summary counts
    n_success = sum(1 for r in results if r["status"] == "success")
    n_failed  = sum(1 for r in results if r["status"] == "failed")
    lines.append("---\n\n")
    lines.append(
        f"**Total:** {len(results)} modules | "
        f"**Successful:** {n_success} | "
        f"**Failed:** {n_failed}\n"
    )

    report_path.write_text("".join(lines), encoding="utf-8")
    return report_path


# ── Main ──────────────────────────────────────────────────────────────────────

def build_module_args(
    module: dict,
    output_dir: Path,
    root_context: str,
    skip_contracts: bool,
    force_research: bool,
    force_plan: bool,
) -> types.SimpleNamespace:
    """Build the args namespace that pipeline.run_pipeline() expects."""
    return types.SimpleNamespace(
        module_name    = module["name"],
        module_path    = str(module["path"]),
        spring_jar     = None,   # Orchestrator doesn't manage JARs
        quarkus_jar    = None,
        output_dir     = str(output_dir / module["name"]),
        root_context   = root_context,
        skip_contracts = skip_contracts,
        force_research = force_research,
        force_plan     = force_plan,
        resume         = False,
    )


def main():
    p = argparse.ArgumentParser(
        description="Autonomous multi-module Spring → Quarkus migration orchestrator"
    )
    p.add_argument(
        "--projects-dir", required=True,
        help="Root directory containing one or more Spring Boot modules"
    )
    p.add_argument(
        "--output-dir", required=True,
        help="Directory where per-module migration artifacts are written"
    )
    p.add_argument(
        "--root-context", default="MIGRATION_ROOT_CONTEXT.md",
        help="Path to MIGRATION_ROOT_CONTEXT.md (Spring→Quarkus rules)"
    )
    p.add_argument(
        "--skip-contracts", action="store_true",
        help="Skip Phase 0 contract capture (no pre-built Spring JARs needed)"
    )
    p.add_argument(
        "--force-research", action="store_true",
        help="Re-run research even if research.md already exists"
    )
    p.add_argument(
        "--force-plan", action="store_true",
        help="Re-run planning even if plan.json already exists"
    )
    args = p.parse_args()

    projects_dir = Path(args.projects_dir)
    output_dir   = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # ── Discover modules ───────────────────────────────────────────────────
    print(f"\n🔍 Discovering Spring Boot modules in: {projects_dir}")
    modules = discover_modules(projects_dir)

    if not modules:
        print("  ❌ No Spring Boot modules found (no pom.xml with spring-boot-starter)")
        sys.exit(1)

    print(f"  Found {len(modules)} module(s):")
    for m in modules:
        print(f"    • {m['name']}  ({m['path']})")

    # ── Import pipeline ────────────────────────────────────────────────────
    sys.path.insert(0, str(Path(__file__).parent))
    try:
        from pipeline import run_pipeline
    except ImportError:
        print("❌ pipeline.py not found in the same directory as orchestrator.py")
        sys.exit(1)

    # ── Run each module sequentially ───────────────────────────────────────
    results = []
    for i, module in enumerate(modules, 1):
        print(f"\n{'═'*60}")
        print(f"  [{i}/{len(modules)}] Migrating: {module['name']}")
        print(f"{'═'*60}")

        module_args = build_module_args(
            module       = module,
            output_dir   = output_dir,
            root_context = args.root_context,
            skip_contracts = args.skip_contracts,
            force_research = args.force_research,
            force_plan   = args.force_plan,
        )

        result = run_pipeline(module_args)
        results.append(result)

        status_icon = _status_icon(result["status"])
        print(f"\n  [{i}/{len(modules)}] {module['name']}: {status_icon}")
        if result.get("error"):
            print(f"  Error: {result['error']}")

    # ── Aggregate report ───────────────────────────────────────────────────
    print(f"\n{'═'*60}")
    print(f"  Generating aggregate migration report...")
    report_path = write_aggregate_report(results, output_dir)
    print(f"  ✅ Report: {report_path}")
    print(f"{'═'*60}\n")

    # ── Final summary ──────────────────────────────────────────────────────
    n_success = sum(1 for r in results if r["status"] == "success")
    n_failed  = sum(1 for r in results if r["status"] == "failed")
    print(f"  Modules: {len(results)} total | {n_success} succeeded | {n_failed} failed")
    if n_failed > 0:
        print(f"\n  Failed modules:")
        for r in results:
            if r["status"] == "failed":
                print(f"    • {r['module']}: {r.get('error', '')[:120]}")

    # Also save results as JSON for programmatic consumption
    results_json = output_dir / "migration-results.json"
    # Make results JSON-serialisable (deferred_stops may contain non-serialisable objects)
    clean_results = []
    for r in results:
        cr = dict(r)
        cr["deferred_stops"] = [
            d if isinstance(d, dict) else {"raw": str(d)}
            for d in r.get("deferred_stops", [])
        ]
        clean_results.append(cr)
    results_json.write_text(json.dumps(clean_results, indent=2))

    sys.exit(0 if n_failed == 0 else 1)


if __name__ == "__main__":
    main()
