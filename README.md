# Spring Boot → Quarkus Automated Migration Tool

A fully autonomous, multi-agent AI system that migrates Spring Boot applications to Quarkus.
It discovers your Spring modules, analyzes the source code, generates an executable migration plan,
applies all changes, verifies API equivalence, and produces a detailed report — with zero human
intervention required for the common case.

---

## Architecture

```
orchestrator.py          ← Multi-module entry point (discovers & sequences modules)
    └── pipeline.py      ← Single-module orchestrator (runs all 6 phases)
            ├── research_agent.py   ← Phase 1: Batched source code analysis
            ├── stop_agent.py       ← Phase 1b: STOP sign categorisation & resolution
            ├── planning_agent.py   ← Phase 2: Step-by-step plan generation
            └── (inline logic)      ← Phases 3–6: Implementation, equivalence, fix loop
```

All agents call Claude (`claude-opus-4-6`, 32K output tokens) via the Anthropic API with streaming.

---

## Phases

| # | Phase | Agent | Description |
|---|-------|-------|-------------|
| 0 | Contract Capture | pipeline.py | Starts the Spring JAR, fires HTTP requests at every endpoint, saves golden responses |
| 1 | Research | research_agent.py | Reads all source files in batches, extracts migration-relevant facts, flags STOP signs |
| 1b | STOP Resolution | stop_agent.py | Routes each STOP sign to a specialist sub-agent; auto-fixes what it can, defers the rest |
| 2 | Planning | planning_agent.py | Reads research + STOP fixes, generates a JSON plan of exact file changes |
| 3 | Implementation | pipeline.py | Applies every plan step, runs verify commands, builds with Maven |
| 4 | Equivalence Test | pipeline.py | Starts Quarkus JAR, replays contracts, diffs HTTP status + JSON shape |
| 5 | Fix Loop | pipeline.py | On failures: asks Claude for fixes, applies them, rebuilds — up to 3 cycles |
| 6 | Final Review | pipeline.py | Generates a human-readable migration summary |

---

## Quick Start

### Prerequisites

- Python 3.11+
- Java 21+
- Maven (`./mvnw` wrapper) in each Spring module
- Anthropic API key

```bash
pip install anthropic requests
export ANTHROPIC_API_KEY=sk-ant-...
```

### Single module (no pre-built JARs)

```bash
python3 pipeline.py \
  --module-name  my-service \
  --module-path  ./my-spring-app \
  --output-dir   ./migration-runs/my-service \
  --root-context ./MIGRATION_ROOT_CONTEXT.md \
  --skip-contracts
```

### Single module (with contract capture)

```bash
python3 pipeline.py \
  --module-name  my-service \
  --module-path  ./my-spring-app \
  --spring-jar   ./my-spring-app/target/my-service.jar \
  --quarkus-jar  ./my-quarkus-app/target/quarkus-app/quarkus-run.jar \
  --output-dir   ./migration-runs/my-service \
  --root-context ./MIGRATION_ROOT_CONTEXT.md
```

### Multiple modules (autonomous orchestrator)

```bash
python3 orchestrator.py \
  --projects-dir ./my-spring-apps \
  --output-dir   ./migration-runs \
  --root-context ./MIGRATION_ROOT_CONTEXT.md \
  --skip-contracts
```

### Resume a failed run

```bash
python3 pipeline.py ... --resume
```

---

## CLI Reference

### pipeline.py

| Flag | Required | Description |
|------|----------|-------------|
| `--module-name` | ✅ | Short name used in output filenames (e.g. `orders`) |
| `--module-path` | ✅ | Root directory of the Spring Boot module |
| `--output-dir` | ✅ | Where all migration artifacts are written |
| `--spring-jar` | — | Path to the built Spring JAR (required for contract capture) |
| `--quarkus-jar` | — | Path to the built Quarkus JAR (required for equivalence testing) |
| `--root-context` | — | Path to `MIGRATION_ROOT_CONTEXT.md` (default: `./MIGRATION_ROOT_CONTEXT.md`) |
| `--skip-contracts` | — | Skip Phase 0 (no Spring JAR needed) |
| `--force-research` | — | Re-run research even if `research.md` already exists |
| `--force-plan` | — | Re-run planning even if `plan.json` already exists |
| `--resume` | — | Continue from `progress.json` checkpoint |

### orchestrator.py

| Flag | Required | Description |
|------|----------|-------------|
| `--projects-dir` | ✅ | Root directory containing one or more Spring Boot modules |
| `--output-dir` | ✅ | Where per-module artifacts and aggregate report are written |
| `--root-context` | — | Path to `MIGRATION_ROOT_CONTEXT.md` |
| `--skip-contracts` | — | Skip Phase 0 for all modules |
| `--force-research` | — | Re-run research for all modules |
| `--force-plan` | — | Re-run planning for all modules |

---

## Output Files

Every run writes artifacts under `{output-dir}/{module-name}/`:

```
migration-runs/
└── my-service/
    ├── research.md                ← Merged analysis: controllers, services, repos,
    │                                 entities, config, deps, test files, STOP signs
    ├── research-batch-01.md       ← Raw output from batch 1 (debugging)
    ├── research-batch-02.md       ← Raw output from batch 2
    ├── research-manifest.json     ← Metadata: files analyzed, batches, timestamp
    │
    ├── stop-fixes.json            ← Machine-executable fixes for auto-resolved STOP signs
    ├── stops-resolved.md          ← What was automatically fixed and how
    ├── stops-deferred.md          ← What needs a human decision (with architectural guidance)
    │
    ├── plan.json                  ← Executable migration plan (array of steps)
    ├── plan.md                    ← Human-readable plan summary
    ├── plan-raw.txt               ← Raw Claude response (for debugging)
    │
    ├── progress.json              ← Resume checkpoint (completed steps, results)
    │
    ├── contracts/                 ← Golden HTTP responses captured from Spring
    │   ├── GET_fruits.json
    │   ├── POST_fruits.json
    │   └── manifest.json
    │
    ├── equivalence-report.json    ← Test results: {total, passed, failed, pass_rate}
    ├── equivalence-report.md      ← Human-readable test results with diffs
    │
    ├── fixes-cycle-1.json         ← Fixes applied in auto-fix cycle 1
    ├── fixes-cycle-2.json         ← Fixes applied in auto-fix cycle 2
    │
    └── migration-summary.md       ← Final review: changes made, pass rate, ready for PR?
```

When using `orchestrator.py`, two additional files appear in the top-level `output-dir/`:

```
migration-runs/
├── migration-report.md            ← Aggregate table: all modules, status, equivalence
└── migration-results.json         ← Structured JSON array of all module results
```

### Key file formats

**plan.json** — array of step objects:
```json
{
  "module": "my-service",
  "steps": [
    {
      "step": 1,
      "description": "Delete Spring Boot entry point",
      "file": "src/main/java/org/acme/MyApplication.java",
      "action": "DELETE",
      "changes": [],
      "verify_command": "test ! -f src/main/java/org/acme/MyApplication.java && echo OK",
      "verify_expected": "OK"
    },
    {
      "step": 2,
      "description": "Swap Spring parent POM for Quarkus BOM",
      "file": "pom.xml",
      "action": "MODIFY",
      "changes": [
        { "type": "REPLACE", "find": "<exact text to find>", "replace": "<replacement>" }
      ],
      "verify_command": "grep -c 'quarkus.platform' pom.xml",
      "verify_expected": "1"
    }
  ]
}
```

Supported `action` values: `DELETE`, `CREATE`, `MODIFY`, `RENAME`  
Supported change `type` values: `REPLACE`, `APPEND`, `PREPEND`

**equivalence-report.json**:
```json
{
  "total": 8,
  "passed": 7,
  "failed": 1,
  "pass_rate": "87.5%",
  "failures": [
    {
      "path": "/fruits",
      "issues": ["status mismatch: expected 200 got 404"]
    }
  ]
}
```

---

## STOP Signs

STOP signs are migration blockers detected in the research phase. They are categorised and routed:

| Category | Auto-resolved? | Resolution strategy |
|----------|---------------|---------------------|
| `LAZY_LOADING` | ✅ | Add `@Transactional`, `JOIN FETCH`, or `FetchType.EAGER` |
| `L2_CACHE` | ✅ | Delete Spring JCache/Caffeine config, add `quarkus.hibernate-orm` config |
| `GRAALVM_HINTS` | ✅ | Delete Spring `RuntimeHintsRegistrar` classes |
| `OPEN_TELEMETRY` | ✅ | Swap `opentelemetry-spring-boot-starter` → `quarkus-opentelemetry` |
| `JPQL_QUERY` | ✅ | Convert simple `@Query` to Panache `list()`/`find()` |
| `ASYNC` | ✅ | Add `quarkus-virtual-threads`, replace `@Async` with `@RunOnVirtualThread` |
| `TRANSACTION_PROPAGATION` | ✅ | Replace Spring `@Transactional` import with `jakarta.transaction` |
| `PROTOTYPE_SCOPE` | ❌ | Needs human decision: use `@Dependent`, `Instance<T>`, or `@Produces` factory |
| `SPRING_SECURITY` | ❌ | Needs human decision: OIDC, JWT, Basic Auth, or custom filter |
| `SPRING_BATCH` | ❌ | Needs human decision: Quartz, `@Scheduled`, or separate microservice |

Unresolvable STOP signs are written to `stops-deferred.md` with full architectural guidance and
a checklist of options — the pipeline continues rather than halting.

---

## Resilient File Patching

The implementation phase applies each plan step through a chain of fallback matching strategies,
in order, so that minor hallucinations in the generated find patterns do not block the migration:

1. **Exact string match**
2. **Tab ↔ space normalisation** (4-space indent ↔ tab)
3. **Strip one/two levels of indentation**
4. **Regex with optional trailing XML comments**
5. **Version wildcard** — replaces `<version>X.Y.Z</version>` with `<version>[^<]+</version>`
6. **XML-aware flexible regex** — allows extra child elements between those in the pattern
7. **POM `<parent>` semantic match** — replaces entire `<parent>…</parent>` block when the
   pattern targets Spring Boot starter parent
8. **POM `<dependency>` semantic match** — matches by `<groupId>` + `<artifactId>` only,
   ignoring `<scope>`, `<version>`, and `<exclusions>`

---

## Configuration

Key constants (editable at the top of each file):

| Constant | Default | File | Description |
|----------|---------|------|-------------|
| `MODEL` | `claude-opus-4-6` | all | Anthropic model to use |
| `MAX_TOKENS` | `32000` | all | Max output tokens per Claude call |
| `BATCH_SIZE` | `20` | research_agent.py | Files per research batch |
| `MAX_FIX_CYCLES` | `3` | pipeline.py | Max auto-fix iterations |
| `APP_STARTUP_SEC` | `20` | pipeline.py | Seconds to wait for app health |
| `APP_PORT_SPRING` | `8080` | pipeline.py | Spring app port (contract capture) |
| `APP_PORT_QUARKUS` | `8081` | pipeline.py | Quarkus app port (equivalence test) |

---

## Requirements

```
anthropic>=0.25.0
requests>=2.31.0
```

```bash
pip install anthropic requests
```

Environment:
```bash
export ANTHROPIC_API_KEY=sk-ant-...
```

Java 21+ must be on `PATH` for contract capture and equivalence testing phases.  
Maven wrapper (`./mvnw`) must be present in each Spring module for build steps.

---

## Project Structure

```
.
├── pipeline.py                  ← Main single-module pipeline
├── orchestrator.py              ← Multi-module autonomous orchestrator
├── research_agent.py            ← Phase 1: batched source analysis
├── stop_agent.py                ← Phase 1b: STOP sign resolution
├── planning_agent.py            ← Phase 2: plan generation
├── MIGRATION_ROOT_CONTEXT.md    ← Spring→Quarkus mapping rules (fed to all agents)
└── migration-runs/              ← All output artifacts (gitignored)
    └── {module-name}/
        └── (see Output Files above)
```
