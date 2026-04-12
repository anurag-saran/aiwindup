#!/usr/bin/env python3
"""
Spring → Quarkus Migration: STOP Sign Resolution Agent

Reads research.md, extracts all STOP signs, routes each one to
a specialist sub-agent, applies auto-resolvable fixes, and produces:
  - stops-resolved.md   → what was fixed automatically
  - stops-deferred.md   → what needs a human (with full context to act on)
  - stop-fixes.json     → machine-readable fix steps (same format as plan.json)

Usage:
    python3 stop_agent.py \\
        --module-name benchmark \\
        --module-path ./springboot3 \\
        --output-dir ./migration-runs/benchmark \\
        --root-context ./MIGRATION_ROOT_CONTEXT.md

The output stop-fixes.json is automatically merged into the main plan
by pipeline.py before implementation runs.
"""

import os, sys, json, argparse, re
from pathlib import Path
from datetime import datetime

try:
    import anthropic
except ImportError:
    print("ERROR: pip install anthropic")
    sys.exit(1)

MODEL      = "claude-opus-4-6"
MAX_TOKENS = 32000

def _ask_claude(client, messages, system=None, max_tokens=MAX_TOKENS):
    """Stream a Claude call and return the text."""
    kwargs = dict(model=MODEL, max_tokens=max_tokens, messages=messages)
    if system:
        kwargs["system"] = system
    text = ""
    with client.messages.stream(**kwargs) as stream:
        for chunk in stream.text_stream:
            text += chunk
    return text

# ── STOP sign categories and routing ─────────────────────────────────────────

# Each category: can it be auto-resolved, and which specialist handles it?
STOP_CATEGORIES = {
    "LAZY_LOADING": {
        "keywords": ["lazy", "LazyInitializationException", "LAZY", "OneToMany", "ManyToOne"],
        "auto": True,
        "specialist": "lazy_loading_specialist",
        "description": "Lazy-loaded JPA associations accessed outside transaction",
    },
    "L2_CACHE": {
        "keywords": ["L2", "JCache", "Caffeine", "hibernate-jcache", "@Cacheable", "@Cache", "second_level_cache"],
        "auto": True,
        "specialist": "l2_cache_specialist",
        "description": "Hibernate second-level cache (JCache/Caffeine) configuration",
    },
    "GRAALVM_HINTS": {
        "keywords": ["GraalVM", "RuntimeHints", "ImportRuntimeHints", "reflect-config", "NativeConfiguration"],
        "auto": True,
        "specialist": "graalvm_specialist",
        "description": "Spring GraalVM native image reflection hints",
    },
    "OPEN_TELEMETRY": {
        "keywords": ["@WithSpan", "@SpanAttribute", "opentelemetry-spring-boot-starter", "OpenTelemetry"],
        "auto": True,
        "specialist": "otel_specialist",
        "description": "OpenTelemetry tracing annotations and wiring",
    },
    "JPQL_QUERY": {
        "keywords": ["@Query", "JPQL", "nativeQuery"],
        "auto": True,
        "specialist": "jpql_specialist",
        "description": "@Query annotations that may need Panache rewrite",
    },
    "ASYNC": {
        "keywords": ["@Async", "AsyncConfigurer", "ThreadPoolTaskExecutor"],
        "auto": True,
        "specialist": "async_specialist",
        "description": "Spring @Async methods — need virtual thread or Quarkus reactive mapping",
    },
    "PROTOTYPE_SCOPE": {
        "keywords": ["@Scope(\"prototype\")", "@Scope('prototype')", "SCOPE_PROTOTYPE"],
        "auto": False,  # Needs human — semantics truly differ
        "specialist": None,
        "description": "Spring prototype scope — CDI @Dependent has different lifecycle semantics",
        "escalation_guidance": (
            "Spring @Scope('prototype') creates a new instance per injection point. "
            "CDI @Dependent is close but not identical — it's tied to the owning bean's lifecycle. "
            "Options:\n"
            "1. Use @Dependent if stateless (most common case — safe default)\n"
            "2. Use Instance<T> injection for true prototype-per-use\n"
            "3. Use a @Produces factory method\n"
            "Decision needed per usage site."
        ),
    },
    "SPRING_SECURITY": {
        "keywords": ["WebSecurityConfigurerAdapter", "SecurityFilterChain", "HttpSecurity",
                     "spring-boot-starter-security", "SecurityConfig", "@EnableWebSecurity"],
        "auto": False,
        "specialist": None,
        "description": "Spring Security — no direct equivalent, requires Quarkus OIDC/Elytron redesign",
        "escalation_guidance": (
            "Spring Security has no 1:1 Quarkus equivalent. Migration path depends on auth model:\n"
            "- OAuth2/OIDC → quarkus-oidc extension\n"
            "- JWT → quarkus-smallrye-jwt\n"
            "- Basic Auth → quarkus-elytron-security-properties-file\n"
            "- Custom filters → Quarkus JAX-RS ContainerRequestFilter\n"
            "Requires architecture decision before any code change."
        ),
    },
    "SPRING_BATCH": {
        "keywords": ["spring-batch", "Job", "Step", "JobBuilderFactory", "StepBuilderFactory"],
        "auto": False,
        "specialist": None,
        "description": "Spring Batch — no Quarkus equivalent, requires redesign",
        "escalation_guidance": (
            "Spring Batch has no Quarkus equivalent extension. Options:\n"
            "1. Quartz Scheduler + custom job logic\n"
            "2. Quarkus @Scheduled for simple cases\n"
            "3. Keep as Spring Batch microservice, call via REST/messaging\n"
            "Requires scope decision before migration."
        ),
    },
    "TRANSACTION_PROPAGATION": {
        "keywords": ["REQUIRES_NEW", "MANDATORY", "NESTED", "propagation="],
        "auto": True,
        "specialist": "transaction_specialist",
        "description": "Non-default Spring transaction propagation settings",
    },
}

# ── Specialists ───────────────────────────────────────────────────────────────

def lazy_loading_specialist(client, stop_detail: str, module_path: Path) -> list[dict]:
    """Fix lazy-loaded associations by adding JOIN FETCH or adjusting @Transactional scope."""
    # Collect entity, repository, and service file contents so Claude has real context
    file_context = ""
    if module_path.exists():
        for f in sorted((module_path / "src/main/java").rglob("*.java")):
            try:
                content = f.read_text(encoding="utf-8")
                # Include files with lazy-loading relevant annotations
                if any(kw in content for kw in
                       ["@OneToMany", "@ManyToOne", "@ManyToMany",
                        "FetchType", "PanacheRepository", "@Repository",
                        "@Transactional", "findAll", "listAll"]):
                    rel = f.relative_to(module_path)
                    file_context += f"\n### {rel}\n```java\n{content[:3000]}\n```\n"
            except Exception:
                pass

    prompt = f"""You are fixing lazy-loaded JPA associations for a Quarkus migration.
Quarkus has OSIV (Open Session In View) OFF by default. Any lazy association accessed
outside an active transaction will throw LazyInitializationException.

STOP sign detail:
{stop_detail}

Actual source files in this module:
{file_context if file_context else "(no Java files found)"}

Using the actual file contents above, produce fix steps as a JSON array.
Supported actions: DELETE, CREATE, MODIFY (with REPLACE/APPEND/PREPEND change types only).
File paths must exactly match the paths shown above (relative to module root).

Each fix must be one of:
A) Change FetchType to EAGER on the @OneToMany/@ManyToOne (only if the association is
   always needed — prefer JOIN FETCH for optional cases)
B) Add or update a repository query method to use JOIN FETCH
C) Wrap the service method that accesses the lazy field in @Transactional

Output ONLY a JSON array of fix steps.
If you cannot safely determine the fix from the file contents, output [] — do not guess.
"""
    raw = _ask_claude(client, messages=[{"role": "user", "content": prompt}])
    return _extract_json_array(raw)


def l2_cache_specialist(client, stop_detail: str, module_path: Path) -> list[dict]:
    """Replace Spring JCache/Caffeine L2 config with Quarkus native config."""
    # Detect actual config file used by the project
    resources = module_path / "src/main/resources"
    if (resources / "application.yml").exists():
        config_file = "src/main/resources/application.yml"
        config_format = "YAML"
        config_snippet = (
            "  hibernate-orm:\\n"
            "    second-level-caching-enabled: true\\n"
            "    cache:\\n"
            "      \\\"org.acme.domain.Store\\\":\\n"
            "        expiration:\\n"
            "          max-idle: PT10M\\n"
            "        memory:\\n"
            "          object-count: 1000"
        )
        verify_cmd = f"grep -c 'second-level-caching-enabled' {config_file}"
    elif (resources / "application.yaml").exists():
        config_file = "src/main/resources/application.yaml"
        config_format = "YAML"
        config_snippet = (
            "  hibernate-orm:\\n"
            "    second-level-caching-enabled: true"
        )
        verify_cmd = f"grep -c 'second-level-caching-enabled' {config_file}"
    else:
        config_file = "src/main/resources/application.properties"
        config_format = "properties"
        config_snippet = (
            "\\nquarkus.hibernate-orm.second-level-caching-enabled=true\\n"
            "quarkus.hibernate-orm.cache.\\\"org.acme.domain.Store\\\".expiration.max-idle=PT10M\\n"
            "quarkus.hibernate-orm.cache.\\\"org.acme.domain.Store\\\".memory.object-count=1000"
        )
        verify_cmd = f"grep -c 'second-level-caching-enabled' {config_file}"

    # Find any Spring L2 cache config classes to delete
    config_classes = []
    if module_path.exists():
        for f in (module_path / "src/main/java").rglob("*.java"):
            try:
                content = f.read_text()
                if "JCacheRegionFactory" in content or "jcache" in content or \
                   ("@Configuration" in content and "cache" in content.lower()):
                    config_classes.append(str(f.relative_to(module_path)))
            except Exception:
                pass

    delete_steps = []
    for i, cls_path in enumerate(config_classes):
        delete_steps.append({
            "step": i + 1,
            "description": f"Delete Spring L2 cache config class: {cls_path.split('/')[-1]}",
            "file": cls_path,
            "action": "DELETE",
            "changes": [],
            "verify_command": f"test ! -f {cls_path} && echo OK",
            "verify_expected": "OK",
        })

    # Add config step
    n = len(delete_steps) + 1
    config_step = {
        "step": n,
        "description": f"Add Quarkus L2 cache config to {config_file}",
        "file": config_file,
        "action": "MODIFY",
        "changes": [{"type": "APPEND", "text": config_snippet}],
        "verify_command": verify_cmd,
        "verify_expected": "1",
    }

    return delete_steps + [config_step]


def graalvm_specialist(client, stop_detail: str, module_path: Path) -> list[dict]:
    """Delete Spring GraalVM hint classes — Quarkus handles this at build time."""
    prompt = f"""You are removing Spring GraalVM native image hint classes for Quarkus migration.

STOP sign detail:
{stop_detail}

Quarkus handles reflection registration automatically via build-time processing.
Spring's @ImportRuntimeHints, RuntimeHintsRegistrar, and GraalVM @Configuration classes
should be DELETED. They have no Quarkus equivalent and will cause compile errors.

If any class uses @RegisterForReflection (Quarkus native annotation) — keep those.
Only delete Spring-specific hint infrastructure.

Produce DELETE fix steps for each Spring GraalVM class found.
Output ONLY a JSON array of fix steps. If no files to delete, output [].
"""
    raw = _ask_claude(client, messages=[{"role": "user", "content": prompt}])
    return _extract_json_array(raw)


def otel_specialist(client, stop_detail: str, module_path: Path) -> list[dict]:
    """@WithSpan/@SpanAttribute work in Quarkus — just swap the pom dependency."""
    prompt = f"""You are migrating OpenTelemetry from Spring Boot to Quarkus.

STOP sign detail:
{stop_detail}

Good news: @WithSpan and @SpanAttribute from io.opentelemetry.instrumentation.annotations
work identically in Quarkus via quarkus-opentelemetry. The annotations need NO changes.

The only fix needed is in pom.xml:
- REMOVE: opentelemetry-spring-boot-starter dependency
- ADD: quarkus-opentelemetry extension

Output ONLY a JSON array with the pom.xml fix:
[
  {{
    "step": 1,
    "description": "Replace opentelemetry-spring-boot-starter with quarkus-opentelemetry",
    "file": "pom.xml",
    "action": "MODIFY",
    "changes": [
      {{
        "type": "REPLACE",
        "find": "<artifactId>opentelemetry-spring-boot-starter</artifactId>",
        "replace": "<artifactId>quarkus-opentelemetry</artifactId>"
      }}
    ],
    "verify_command": "grep -c 'quarkus-opentelemetry' pom.xml",
    "verify_expected": "1"
  }}
]
"""
    raw = _ask_claude(client, messages=[{"role": "user", "content": prompt}])
    return _extract_json_array(raw)


def jpql_specialist(client, stop_detail: str, module_path: Path) -> list[dict]:
    """Convert @Query JPQL to Panache list()/find() calls where possible."""
    prompt = f"""You are converting Spring Data @Query JPQL methods to Panache equivalents.

STOP sign detail:
{stop_detail}

Rules:
- Simple WHERE clauses → Panache list("field = ?1", value) or find("field", value)
- JOIN FETCH queries → Keep as Panache list("FROM Entity e LEFT JOIN FETCH e.rel WHERE ...")
- Complex aggregations (GROUP BY, HAVING, subqueries) → Keep as @Query (Panache supports it)
- Native SQL queries (@Query(nativeQuery=true)) → Keep as @Query with nativeQuery=true

Output ONLY a JSON array of fix steps.
If a query is too complex to convert safely, include a "comment" field explaining why
and set "action": "SKIP" — the pipeline will add it to stops-deferred.md.
"""
    raw = _ask_claude(client, messages=[{"role": "user", "content": prompt}])
    return _extract_json_array(raw)


def async_specialist(client, stop_detail: str, module_path: Path) -> list[dict]:
    """Map Spring @Async to Quarkus virtual threads or @RunOnVirtualThread."""
    prompt = f"""You are migrating Spring @Async methods to Quarkus.

STOP sign detail:
{stop_detail}

Quarkus options for async:
1. @RunOnVirtualThread — simplest, for blocking code that should run on virtual threads
2. Uni<T> return type with Mutiny — for reactive pipelines
3. @Blocking annotation — marks a method as blocking (runs on worker thread pool)

Default recommendation: Replace @Async with @RunOnVirtualThread for JVM mode.
This requires adding quarkus-virtual-threads to pom.xml.

Remove:
- @EnableAsync from any @Configuration class
- @Async from methods → replace with @RunOnVirtualThread
- AsyncConfigurer implementations → delete
- ThreadPoolTaskExecutor @Bean → delete

Output ONLY a JSON array of fix steps.
"""
    raw = _ask_claude(client, messages=[{"role": "user", "content": prompt}])
    return _extract_json_array(raw)


def transaction_specialist(client, stop_detail: str, module_path: Path) -> list[dict]:
    """Handle non-default Spring transaction propagation settings."""
    prompt = f"""You are fixing Spring transaction propagation settings for Quarkus migration.

STOP sign detail:
{stop_detail}

Quarkus uses Jakarta Transactions. Most propagation values map directly:
- REQUIRED → REQUIRED (default, same)
- REQUIRES_NEW → REQUIRES_NEW (same, but import changes)
- SUPPORTS → SUPPORTS (same)
- MANDATORY → MANDATORY (same)
- NESTED → NOT SUPPORTED in Quarkus — replace with REQUIRES_NEW as closest equivalent
- NOT_SUPPORTED → NOT_SUPPORTED (same)

Fix needed: Change import from:
  org.springframework.transaction.annotation.Transactional
To:
  jakarta.transaction.Transactional

Note: @Transactional(propagation=NESTED) → flag as comment, use REQUIRES_NEW.

Output ONLY a JSON array of fix steps.
"""
    raw = _ask_claude(client, messages=[{"role": "user", "content": prompt}])
    return _extract_json_array(raw)


# Map category to specialist function
SPECIALISTS = {
    "lazy_loading_specialist":    lazy_loading_specialist,
    "l2_cache_specialist":        l2_cache_specialist,
    "graalvm_specialist":         graalvm_specialist,
    "otel_specialist":            otel_specialist,
    "jpql_specialist":            jpql_specialist,
    "async_specialist":           async_specialist,
    "transaction_specialist":     transaction_specialist,
}

# ── STOP sign extractor ───────────────────────────────────────────────────────

EXTRACT_SYSTEM = """You are a STOP sign parser for a Spring → Quarkus migration.
Read a research.md and extract every STOP sign into structured JSON.
Output ONLY a JSON array. No explanation."""

EXTRACT_USER = """Extract all STOP signs from this research document.

{research}

Output a JSON array:
[
  {{
    "id": "stop_001",
    "raw_text": "exact text of the STOP sign from research.md",
    "category": "LAZY_LOADING",
    "affected_files": ["Fruit.java", "FruitRepository.java"],
    "description": "brief description"
  }}
]

Valid categories: {categories}

If a STOP sign doesn't match any category, use "UNKNOWN".
"""

def extract_stops(client, research_path: Path) -> list[dict]:
    research = research_path.read_text()
    raw = _ask_claude(client, system=EXTRACT_SYSTEM, messages=[{"role": "user", "content": EXTRACT_USER.format(
            research=research,
            categories=", ".join(STOP_CATEGORIES.keys()),
        )}])
    return _extract_json_array(raw)

# ── Main resolution logic ─────────────────────────────────────────────────────

def resolve_stops(
    client,
    module_path: Path,
    output_dir: Path,
    research_path: Path,
) -> tuple[list[dict], list[dict]]:
    """
    Route each STOP sign to its specialist or escalation queue.
    Returns (fix_steps, deferred_stops).
    """
    print("  🔍 Extracting STOP signs from research.md...")
    stops = extract_stops(client, research_path)
    print(f"  📋 Found {len(stops)} STOP signs")

    all_fix_steps = []
    resolved = []
    deferred = []

    for stop in stops:
        cat = stop.get("category", "UNKNOWN")
        sid = stop.get("id", "?")
        category_info = STOP_CATEGORIES.get(cat, {})

        print(f"\n  ▸ [{sid}] {cat}: {stop.get('description','')[:60]}")

        if not category_info:
            # Unknown category — escalate
            print(f"    ⚠️  Unknown category — deferring")
            deferred.append({**stop, "reason": "Unknown STOP sign category"})
            continue

        if not category_info.get("auto", False):
            # Non-auto-resolvable — escalate with guidance
            guidance = category_info.get("escalation_guidance", "No guidance available.")
            print(f"    🚨 Requires human decision — deferring with guidance")
            deferred.append({
                **stop,
                "reason": "Requires human architectural decision",
                "guidance": guidance,
                "category_description": category_info["description"],
            })
            continue

        # Auto-resolvable — run specialist
        specialist_name = category_info["specialist"]
        specialist_fn = SPECIALISTS.get(specialist_name)

        if not specialist_fn:
            print(f"    ⚠️  Specialist '{specialist_name}' not implemented — deferring")
            deferred.append({**stop, "reason": f"Specialist not implemented: {specialist_name}"})
            continue

        print(f"    🤖 Running {specialist_name}...")
        try:
            fix_steps = specialist_fn(client, stop["raw_text"], module_path)

            # Filter out SKIP steps
            skip_steps = [s for s in fix_steps if s.get("action") == "SKIP"]
            real_steps = [s for s in fix_steps if s.get("action") != "SKIP"]

            if skip_steps:
                for sk in skip_steps:
                    print(f"    ↩️  Specialist deferred: {sk.get('comment','')[:80]}")
                    deferred.append({**stop, "reason": sk.get("comment", "Specialist deferred")})

            if real_steps:
                # Renumber steps to avoid conflicts
                offset = len(all_fix_steps)
                for i, step in enumerate(real_steps):
                    step["step"] = offset + i + 1
                    step["stop_id"] = sid
                all_fix_steps.extend(real_steps)
                print(f"    ✅ {len(real_steps)} fix steps generated")
                resolved.append({**stop, "fix_steps": len(real_steps)})
            else:
                print(f"    ⚠️  Specialist returned no fixes — deferring")
                deferred.append({**stop, "reason": "Specialist returned no actionable fixes"})

        except Exception as e:
            print(f"    ❌ Specialist failed: {e}")
            deferred.append({**stop, "reason": f"Specialist error: {e}"})

    # Deduplicate: same (file, action) pair from multiple STOP signs of the same category
    seen_ops: dict[tuple, int] = {}  # (file, action) → index in deduped list
    deduped_steps: list[dict] = []
    for step in all_fix_steps:
        key = (step.get("file", ""), step.get("action", ""))
        if key in seen_ops:
            # Keep the first occurrence; skip duplicates but log them
            pass
        else:
            seen_ops[key] = len(deduped_steps)
            deduped_steps.append(step)
    # Renumber after dedup
    for i, step in enumerate(deduped_steps):
        step["step"] = i + 1

    if len(deduped_steps) < len(all_fix_steps):
        removed = len(all_fix_steps) - len(deduped_steps)
        print(f"  🔁 Deduplicated {removed} redundant fix step(s)")

    return deduped_steps, resolved, deferred

# ── Output writers ────────────────────────────────────────────────────────────

def write_resolved_md(path: Path, resolved: list, fix_steps: list):
    lines = [
        "# STOP Signs: Auto-Resolved\n\n",
        f"**{len(resolved)} STOP signs resolved automatically**\n",
        f"**{len(fix_steps)} fix steps generated**\n\n",
        "These have been added to `stop-fixes.json` and will run before implementation.\n\n",
        "---\n\n",
    ]
    for s in resolved:
        lines.append(f"## ✅ {s['id']}: {s['category']}\n")
        lines.append(f"**Description:** {s.get('description','')}\n")
        lines.append(f"**Fix steps generated:** {s.get('fix_steps', 0)}\n\n")
    path.write_text("".join(lines))


def write_deferred_md(path: Path, deferred: list):
    lines = [
        "# STOP Signs: Deferred (Human Decision Required)\n\n",
        f"**{len(deferred)} STOP signs could not be auto-resolved.**\n\n",
        "These features are **not migrated** in the current run.\n",
        "Each entry below includes guidance on how to resolve it.\n\n",
        "---\n\n",
    ]
    for s in deferred:
        lines.append(f"## 🚨 {s['id']}: {s['category']}\n")
        lines.append(f"**Description:** {s.get('description','')}\n")
        lines.append(f"**Affected files:** {', '.join(s.get('affected_files', []))}\n")
        lines.append(f"**Why deferred:** {s.get('reason','')}\n\n")
        if s.get("guidance"):
            lines.append(f"**How to resolve:**\n\n{s['guidance']}\n\n")
        lines.append("**Action required:**\n")
        lines.append("- [ ] Read the guidance above\n")
        lines.append("- [ ] Create a follow-up ticket\n")
        lines.append("- [ ] Implement manually or run a specialist agent\n\n")
        lines.append("---\n\n")
    path.write_text("".join(lines))

# ── Helpers ───────────────────────────────────────────────────────────────────

def _extract_json_array(raw: str) -> list:
    try:
        return json.loads(raw)
    except Exception:
        match = re.search(r'\[.*\]', raw, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except Exception:
                pass
    return []

# ── CLI ───────────────────────────────────────────────────────────────────────

def main():
    p = argparse.ArgumentParser(description="STOP sign resolution agent")
    p.add_argument("--module-name",  required=True)
    p.add_argument("--module-path",  required=True)
    p.add_argument("--output-dir",   required=True)
    p.add_argument("--root-context", default="MIGRATION_ROOT_CONTEXT.md")
    args = p.parse_args()

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("ERROR: export ANTHROPIC_API_KEY=sk-ant-...")
        sys.exit(1)

    client     = anthropic.Anthropic(api_key=api_key)
    module_path = Path(args.module_path)
    output_dir  = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    research_path = output_dir / "research.md"
    if not research_path.exists():
        print(f"ERROR: research.md not found at {research_path}")
        print("Run research_agent.py first.")
        sys.exit(1)

    print(f"\n🚦 STOP Sign Resolution Agent: {args.module_name}")
    print(f"{'='*56}")

    fix_steps, resolved, deferred = resolve_stops(
        client, module_path, output_dir, research_path
    )

    # Write outputs
    stop_fixes_path = output_dir / "stop-fixes.json"
    stop_fixes_path.write_text(json.dumps({
        "module": args.module_name,
        "generated": datetime.now().isoformat(),
        "steps": fix_steps,
    }, indent=2))

    write_resolved_md(output_dir / "stops-resolved.md", resolved, fix_steps)
    write_deferred_md(output_dir / "stops-deferred.md", deferred)

    print(f"\n{'='*56}")
    print(f"✅ Done")
    print(f"  Auto-resolved: {len(resolved)} STOP signs → {len(fix_steps)} fix steps")
    print(f"  Deferred:      {len(deferred)} STOP signs (human decision needed)")
    print(f"\n  Files written:")
    print(f"    {output_dir}/stop-fixes.json      ← merged into plan by pipeline.py")
    print(f"    {output_dir}/stops-resolved.md    ← what was fixed")
    print(f"    {output_dir}/stops-deferred.md    ← what still needs attention")
    if deferred:
        print(f"\n  ⚠️  Open stops-deferred.md — {len(deferred)} items need follow-up")


if __name__ == "__main__":
    main()
