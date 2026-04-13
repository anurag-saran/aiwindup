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

### Fastest path — use the convenience script

`run_migration.sh` is a pre-configured wrapper around `pipeline.py` for the `springboot3` module
in this repo. Edit it to point at your module, then run:

```bash
bash run_migration.sh
```

Contents of `run_migration.sh`:
```bash
export ANTHROPIC_API_KEY="sk-ant-..."
python3 pipeline.py \
  --module-name springboot3 \
  --module-path ./spring-quarkus-perf-comparison/springboot3 \
  --output-dir  ./migration-runs/springboot3 \
  --root-context ./MIGRATION_ROOT_CONTEXT.md \
  --skip-contracts
```

### Single module — no pre-built JARs

```bash
python3 pipeline.py \
  --module-name  my-service \
  --module-path  ./my-spring-app \
  --output-dir   ./migration-runs/my-service \
  --root-context ./MIGRATION_ROOT_CONTEXT.md \
  --skip-contracts
```

### Single module — with contract capture and equivalence testing

Build both JARs first, then:

```bash
python3 pipeline.py \
  --module-name  my-service \
  --module-path  ./my-spring-app \
  --spring-jar   ./my-spring-app/target/my-service.jar \
  --quarkus-jar  ./my-quarkus-app/target/quarkus-app/quarkus-run.jar \
  --output-dir   ./migration-runs/my-service \
  --root-context ./MIGRATION_ROOT_CONTEXT.md
```

### Multiple modules — autonomous orchestrator

```bash
python3 orchestrator.py \
  --projects-dir ./my-spring-apps \
  --output-dir   ./migration-runs \
  --root-context ./MIGRATION_ROOT_CONTEXT.md \
  --skip-contracts
```

### Resume a failed run

Progress is checkpointed after every step. If the pipeline fails or is interrupted, re-run the
exact same command — it will skip completed steps and continue from where it left off:

```bash
bash run_migration.sh        # re-run as-is; pipeline reads progress.json automatically
```

To force a full re-run from scratch (wipes progress):

```bash
rm -rf ./migration-runs/my-service
bash run_migration.sh
```

To force only the research or planning phase to re-run:

```bash
python3 pipeline.py ... --force-research   # re-run Phase 1 even if research.md exists
python3 pipeline.py ... --force-plan       # re-run Phase 2 even if plan.json exists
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
| `--skip-contracts` | — | Skip Phase 0 — no Spring JAR needed, no equivalence testing |
| `--force-research` | — | Re-run research even if `research.md` already exists |
| `--force-plan` | — | Re-run planning even if `plan.json` already exists |
| `--resume` | — | Continue from `progress.json` checkpoint (default behaviour on re-run) |

### orchestrator.py

| Flag | Required | Description |
|------|----------|-------------|
| `--projects-dir` | ✅ | Root directory containing one or more Spring Boot modules |
| `--output-dir` | ✅ | Where per-module artifacts and aggregate report are written |
| `--root-context` | — | Path to `MIGRATION_ROOT_CONTEXT.md` |
| `--skip-contracts` | — | Skip Phase 0 for all modules |
| `--force-research` | — | Re-run research for all modules |
| `--force-plan` | — | Re-run planning for all modules |

### research_agent.py (standalone)

Runs only Phase 1 — useful for inspecting the research document before committing to a plan:

```bash
python3 research_agent.py \
  --module-path  ./my-spring-app \
  --module-name  my-service \
  --output-dir   ./migration-runs/my-service \
  --root-context ./MIGRATION_ROOT_CONTEXT.md \
  --batch-size   20
```

| Flag | Required | Description |
|------|----------|-------------|
| `--module-path` | ✅ | Root directory of the Spring module |
| `--module-name` | ✅ | Short name for output files |
| `--output-dir` | ✅ | Where to write `research.md` and batch files |
| `--root-context` | — | Path to `MIGRATION_ROOT_CONTEXT.md` |
| `--batch-size` | — | Files per Claude call (default: 20) |
| `--resume` | — | Skip already-completed batches |
| `--dry-run` | — | List files without calling the API |

### planning_agent.py (standalone)

Runs only Phase 2 — requires `research.md` to already exist:

```bash
python3 planning_agent.py \
  --module-name  my-service \
  --output-dir   ./migration-runs/my-service \
  --root-context ./MIGRATION_ROOT_CONTEXT.md \
  --module-path  ./my-spring-app
```

| Flag | Required | Description |
|------|----------|-------------|
| `--module-name` | ✅ | Short name — must match the research run |
| `--output-dir` | ✅ | Directory containing `research.md` |
| `--root-context` | — | Path to `MIGRATION_ROOT_CONTEXT.md` |
| `--module-path` | — | Used to auto-detect config file format (yml vs properties) |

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
    ├── progress.json              ← Resume checkpoint (completed steps + results)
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

When using `orchestrator.py`, two additional files appear at the top level:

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
      "description": "Replace pom.xml with Quarkus BOM structure",
      "file": "pom.xml",
      "action": "CREATE",
      "content": "<?xml version=\"1.0\"?>...",
      "verify_command": "grep -c 'quarkus-bom' pom.xml",
      "verify_expected": "1"
    }
  ]
}
```

Supported `action` values: `DELETE`, `CREATE`, `MODIFY`, `RENAME`
Supported change `type` values (inside `MODIFY`): `REPLACE`, `APPEND`, `PREPEND`

**progress.json** — used for resuming:
```json
{
  "completed_steps": [1, 2, 3],
  "results": [
    {"step": 1, "status": "ok"},
    {"step": 2, "status": "verify_warning", "error": "Expected '1', got '2'"},
    {"step": 3, "status": "ok"}
  ]
}
```

Step statuses: `ok`, `skipped`, `verify_warning`, `stop_fix_skipped`, `failed`

---

## STOP Signs

STOP signs are migration blockers detected during research. They are categorised and routed to
specialist sub-agents in `stop_agent.py`:

| Category | Auto-resolved? | Resolution strategy |
|----------|---------------|---------------------|
| `LAZY_LOADING` | ✅ | Add `@Transactional`, `JOIN FETCH`, or `FetchType.EAGER` |
| `L2_CACHE` | ✅ | Delete Spring JCache/Caffeine config, add `quarkus.hibernate-orm` YAML config |
| `GRAALVM_HINTS` | ✅ | Delete Spring `RuntimeHintsRegistrar` classes |
| `OPEN_TELEMETRY` | ✅ | Swap `opentelemetry-spring-boot-starter` → `quarkus-opentelemetry` |
| `JPQL_QUERY` | ✅ | Convert simple `@Query` to Panache `list()`/`find()` |
| `ASYNC` | ✅ | Add `quarkus-virtual-threads`, replace `@Async` with `@RunOnVirtualThread` |
| `TRANSACTION_PROPAGATION` | ✅ | Replace Spring `@Transactional` with `jakarta.transaction.Transactional`; map propagation to `TxType` enum |
| `PROTOTYPE_SCOPE` | ❌ | Needs human decision: `@Dependent`, `Instance<T>`, or `@Produces` factory |
| `SPRING_SECURITY` | ❌ | Needs human decision: OIDC, JWT, Basic Auth, or custom filter |
| `SPRING_BATCH` | ❌ | Needs human decision: Quartz, `@Scheduled`, or separate microservice |

Unresolvable STOP signs are written to `stops-deferred.md` with full architectural guidance.
The pipeline continues rather than halting.

---

## Resilient File Patching

The implementation phase (`apply_change`) applies each plan step through a chain of fallback
matching strategies. This means minor whitespace or wording differences in the planner's find
patterns do not block the migration:

1. **Exact string match**
2. **Tab ↔ space normalisation** — converts all leading spaces (groups of 4) to tabs and vice versa, handles multi-level indentation
3. **Strip one/two levels of indentation**
4. **Regex with optional trailing XML/Java comments per line**
5. **Version wildcard** — replaces `<version>X.Y.Z</version>` with a regex wildcard
6. **XML-aware flexible regex** — allows extra child elements between those listed in the pattern
7. **POM `<parent>` semantic match** — replaces entire `<parent>…</parent>` block
8. **POM `<dependency>`/`<plugin>` semantic match** — matches by `<groupId>` prefix + `<artifactId>` only, ignoring `<scope>`, `<version>`, `<exclusions>` and groupId sub-suffixes (e.g. `org.hibernate.orm` matches `org.hibernate.orm.tooling`)

**Idempotency**: If a find pattern is not found, the pipeline checks whether the change was
already applied (replacement text already present, or deleted text already absent). If so, it
skips the individual change and continues rather than failing the whole step. This makes re-runs
after partial failures safe.

**Verify failure policy**:

| Step action | Verify failure behaviour |
|-------------|--------------------------|
| `MODIFY`, `CREATE`, STOP fix | Warning only — apply already confirmed success |
| `DELETE`, `RENAME` | Hard failure — verify is authoritative for these |

---

## Known Planner Rules and Constraints

These rules are baked into the planner prompt (`PLANNING_USER` in `pipeline.py` and `USER_PROMPT`
in `planning_agent.py`). They encode lessons from real migration runs:

### pom.xml
- Always use action `CREATE` to replace the entire pom from scratch — never incrementally `MODIFY` the Spring pom
- Quarkus BOM goes in `<dependencyManagement>` as a `type=pom, scope=import` dependency — never as `<parent>`
- The Quarkus version is auto-detected from the sibling `quarkus3/pom.xml` at planning time
- `quarkus-maven-plugin` version must reference `${quarkus.platform.version}`, not `${project.parent.version}`

### Jakarta @Transactional
- Jakarta `@Transactional` has **no** `propagation` or `readOnly` attributes
- Mapping: `propagation=SUPPORTS` → `@Transactional(Transactional.TxType.SUPPORTS)`
- `readOnly=true` is dropped entirely (add a TODO comment if needed)
- Remove `import static org.springframework.transaction.annotation.Propagation.*`

### Panache repository
- `PanacheRepository.persist()` returns **void** — never assign its return value
- Correct pattern: `repo.persist(entity); return entity;`

### Method references
- When a mapper has overloaded methods (e.g. `FruitMapper.map(Fruit)` and `FruitMapper.map(FruitDTO)`), use an explicit typed lambda instead of a method reference:
  - ✅ `.map(f -> FruitMapper.map((Fruit) f))`
  - ❌ `.map(FruitMapper::map)` — ambiguous, will not compile

### Package names and imports
- Every package name and import in generated code must be taken exactly from the research document
- Never invent or guess package names (e.g. `org.acme.model` vs `org.acme.domain`)

### Sequential step consistency
- Find patterns in step N must match the file **as it will exist after all prior steps have run**, not the original Spring file
- If step 48 replaces `@GetMapping(...)` with `@GET`, step 49 must search for `@GET`, not `@GetMapping(...)`

### Test isolation
- Repository tests must use unique entity names (e.g. append `System.nanoTime()`) to avoid unique-constraint collisions with seeded data from `import.sql` or other tests sharing the same in-memory DB

### YAML verify commands
- Do not use `grep -c 'quarkus.datasource'` on YAML files — YAML uses nested indentation, not dotted keys
- Use the actual YAML key token (e.g. `grep -c 'datasource:'`) or omit `verify_expected` entirely

---

## Configuration

Key constants (editable at the top of each file):

| Constant | Default | File | Description |
|----------|---------|------|-------------|
| `MODEL` | `claude-opus-4-6` | all | Anthropic model to use |
| `MAX_TOKENS` | `32000` | all | Max output tokens per Claude call |
| `BATCH_SIZE` | `20` | research_agent.py | Files per research batch |
| `MAX_FIX_CYCLES` | `3` | pipeline.py | Max auto-fix iterations after equivalence failure |
| `APP_STARTUP_SEC` | `20` | pipeline.py | Seconds to wait for app health check |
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
export ANTHROPIC_API_KEY=sk-ant-...
```

Java 21+ must be on `PATH` for contract capture and equivalence testing phases.
Maven wrapper (`./mvnw`) must be present in each Spring module for build steps.

---

## Project Structure

```
.
├── pipeline.py                  ← Main single-module pipeline (all 6 phases)
├── orchestrator.py              ← Multi-module autonomous orchestrator
├── research_agent.py            ← Phase 1: batched source analysis
├── stop_agent.py                ← Phase 1b: STOP sign resolution specialists
├── planning_agent.py            ← Phase 2: migration plan generation (standalone)
├── run_migration.sh             ← Pre-configured convenience wrapper for this repo
├── MIGRATION_ROOT_CONTEXT.md    ← Spring→Quarkus mapping rules (fed to all agents)
└── migration-runs/              ← All output artifacts (gitignored)
    └── {module-name}/
        └── (see Output Files above)
```
