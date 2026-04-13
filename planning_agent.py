#!/usr/bin/env python3
"""
Spring → Quarkus Migration: Automated Planning Agent

Reads research.md (output of research_agent.py), generates a detailed
step-by-step plan, and writes plan.md ready for human approval.

Usage:
    python3 planning_agent.py \
        --module-name orders \
        --output-dir /path/to/migration-runs/orders \
        --root-context /path/to/MIGRATION_ROOT_CONTEXT.md

Requirements:
    pip install anthropic
    export ANTHROPIC_API_KEY=sk-ant-...
"""

import os
import sys
import argparse
from pathlib import Path
from datetime import datetime

try:
    import anthropic
except ImportError:
    print("ERROR: Run: pip install anthropic")
    sys.exit(1)

MODEL = "claude-opus-4-6"
MAX_TOKENS = 32000

SYSTEM_PROMPT = """You are a Planning Agent for a Spring Boot → Quarkus migration.
You read research documents and produce detailed, step-by-step migration plans.
You write ZERO production code.
Every step in your plan must include exact changes and a testable verification command.
"""

USER_PROMPT = """You are planning the migration of Spring module: {module_name}
Config file format: {config_format}

Your inputs:
1. MIGRATION ROOT CONTEXT (rules and mappings):
{root_context}

2. RESEARCH DOCUMENT (what was found in the code):
{research_doc}

═══════════════════ HARD RULES — READ BEFORE WRITING ANY STEP ═══════════════════

FILE PATHS: Every file path must be taken EXACTLY from the research document above.
Do NOT invent or guess paths. The research lists actual package names and class names —
derive the path from those. Example: class FruitController in package org.acme.rest →
path is src/main/java/org/acme/rest/FruitController.java.

SUPPORTED ACTIONS (use ONLY these):
  DELETE  — remove the file (changes: [])
  CREATE  — write a complete new file (include "content" field with full file text)
  MODIFY  — edit an existing file (use the changes array below)
  RENAME  — move/rename a file (include "target" field with new relative path)

SUPPORTED CHANGE TYPES inside MODIFY (use ONLY these three):
  REPLACE — find an exact string and replace it once
  APPEND  — add text to the very end of the file
  PREPEND — add text to the very start of the file

FORBIDDEN (not implemented, will silently fail):
  ADD_IMPORT, ADD_AFTER, ADD_ANNOTATION, DELETE_LINE, INSERT_BEFORE, INSERT_AFTER

ADDING IMPORTS: Use REPLACE on the last import line to append the new import after it.
Example: find "import org.last.Import;" replace with "import org.last.Import;\\nimport new.Import;"

SEQUENTIAL STEP CONSISTENCY: When multiple steps modify the same file, each step's find
patterns must match the file as it will exist AFTER all previous steps have run — not the
original file. Mentally apply each step in order and write find patterns against the result.
Example: if step N replaces `@GetMapping(produces = MediaType.APPLICATION_JSON_VALUE)` with
`@GET`, then step N+1 must search for `@GET`, NOT for `@GetMapping(...)`.
Never write a find pattern for text that an earlier step already replaced.

VERIFY COMMANDS: verify_expected must exactly match shell output.
  - grep -c counts ALL occurrences including imports — set expected accordingly.
  - For deletions: "test ! -f <path> && echo OK" / "OK"
  - For renames: "test -f <new_path> && echo OK" / "OK"
  - For YAML files: do NOT use grep -c on dotted keys (e.g. 'quarkus.datasource') — YAML
    uses nested indentation, not dotted keys. Use grep on the actual key token instead
    (e.g. grep -c 'datasource:') or omit verify_expected to skip output matching.

CONFIG FILES: This project uses {config_format}. Any config changes must target that file
using the correct syntax for that format.

TEST FILES: The research document includes a "Test Files" section (Section 5b). You MUST
include migration steps for every test file listed there. Follow these rules exactly:

  pom.xml test dependencies — add ALL of these:
    quarkus-junit5, quarkus-junit-mockito (io.quarkus), rest-assured (io.rest-assured),
    assertj-core 3.27.3 (org.assertj), all with scope=test.

  pom.xml failsafe plugin — add inside build/plugins so *IT.java tests run:
    maven-failsafe-plugin with integration-test + verify goals, systemPropertyVariables
    for native.image.path, java.util.logging.manager, maven.home.

  Controller tests — use @InjectMock + Mockito (NOT a real database):
    @QuarkusTest with @InjectMock FruitRepository fruitRepository, stub responses
    with Mockito.when(...).thenReturn(...), verify with Mockito.verify(...),
    assert full response body including nested storePrices/store/address fields.
    Import io.quarkus.test.InjectMock.

  Repository tests — use @QuarkusTest + @Inject with real in-memory DB:
    @QuarkusTest with @Inject FruitRepository, @Test @Transactional methods.

  Spring-only plumbing files (ContainersConfig.java, TestApplication.java,
  SpringBoot3ApplicationTests.java) — DELETE them (action: DELETE).
  Do NOT leave them as stubs — empty Java files without a class declaration cause
  compiler errors.

  Test config — CREATE src/test/resources/application.yml:
    quarkus:
      datasource:
        db-kind: h2
        username: sa
        password: ""
        jdbc:
          url: jdbc:h2:mem:testdb;DB_CLOSE_DELAY=-1;DB_CLOSE_ON_EXIT=FALSE
      hibernate-orm:
        database:
          generation: drop-and-create
        sql-load-script: "no-file"

Do NOT skip test files — unmigrated tests cause build failures.

POM.XML — CRITICAL RULES (failure to follow these causes build errors):
  1. ACTION: Always use action CREATE (not MODIFY) to replace the entire pom.xml in one step.
     Never surgically modify the Spring pom — it leaves broken structure.

  2. BOM IMPORT: The Quarkus BOM must be imported via <dependencyManagement>, NOT as <parent>.
     The correct pattern is:
       <dependencyManagement>
         <dependencies>
           <dependency>
             <groupId>io.quarkus.platform</groupId>
             <artifactId>quarkus-bom</artifactId>
             <version>${quarkus.platform.version}</version>
             <type>pom</type>
             <scope>import</scope>
           </dependency>
         </dependencies>
       </dependencyManagement>
     NEVER put <type>pom</type> inside <parent> — it is invalid Maven syntax.

  3. VERSION: Use the exact same Quarkus version as the sibling quarkus3 module.
     Read it from the research document or from quarkus3/pom.xml. Do NOT invent a version.
     Define it as a property: <quarkus.platform.version>X.Y.Z</quarkus.platform.version>
     Reference it as: <version>${quarkus.platform.version}</version>

  4. DEPENDENCIES vs DEPENDENCYMANAGEMENT: All runtime and test dependencies go in <dependencies>.
     Only BOM imports (with <type>pom</type><scope>import</scope>) go in <dependencyManagement>.

  5. PLUGIN VERSION: The quarkus-maven-plugin version must reference ${quarkus.platform.version},
     NOT ${project.parent.version} (there is no parent).

APPLICATION CONFIG: When generating src/main/resources/application.yml:
  - Use Quarkus devservices for the datasource in dev mode (no hardcoded JDBC URL in root):
      quarkus:
        datasource:
          devservices:
            image-name: postgres:17
  - Move the real JDBC URL, username, and password into a %prod profile block:
      "%prod":
        quarkus:
          datasource:
            username: <value>
            password: <value>
            jdbc:
              url: <value>
  - Rename any Spring SQL init file (data.sql) to import.sql — Quarkus convention.
    Update quarkus.hibernate-orm.sql-load-script to point to import.sql.

═══════════════════════════════════════════════════════════════════════════════════

Produce a migration plan in this EXACT format.
This plan will be executed by an Implementation Agent with no human help mid-flight.

---

# Migration Plan: {module_name}
**Created:** {date}

---

## ⚠️ Out of Scope (STOP Signs — Deferred)
List every STOP sign from Section 6 of the research doc.
These are logged to stops-deferred.md and will NOT block automated implementation.

---

## Step-by-Step Plan

For EACH file that needs changing, write a block exactly like this:

### Step N: [Short description]
**File:** `[exact/relative/path/to/File.java — taken from research doc]`
**Action:** [CREATE / MODIFY / DELETE / RENAME]

**Exact changes (MODIFY only):**
- REPLACE: `[exact text to find]` → `[replacement]`
- APPEND: `[text to add at end]`

**Test to verify:**
```bash
[exact shell command]
```
**Expected output:** [exact string the command must print]

---

## Full Testing Strategy
```bash
./mvnw clean compile   # Must succeed with zero errors
./mvnw test
./mvnw quarkus:dev &
curl http://localhost:8080/q/health
```

---
"""

def main():
    parser = argparse.ArgumentParser(
        description="Automated Planning Agent for Spring → Quarkus migration"
    )
    parser.add_argument("--module-name", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--module-path", help="Spring module root (for config file detection)")
    parser.add_argument("--root-context", default="MIGRATION_ROOT_CONTEXT.md")
    args = parser.parse_args()

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("ERROR: Set ANTHROPIC_API_KEY environment variable")
        sys.exit(1)

    output_dir = Path(args.output_dir)
    research_path = output_dir / "research.md"
    root_context_path = Path(args.root_context)

    if not research_path.exists():
        print(f"ERROR: research.md not found at {research_path}")
        print("Run research_agent.py first.")
        sys.exit(1)

    research_doc = research_path.read_text(encoding="utf-8")
    root_context = root_context_path.read_text(encoding="utf-8") if root_context_path.exists() else ""

    # Detect config format so agent targets the right file and syntax
    config_format = "application.properties"
    if args.module_path:
        resources = Path(args.module_path) / "src/main/resources"
        if (resources / "application.yml").exists():
            config_format = "application.yml (YAML — use YAML syntax for config changes)"
        elif (resources / "application.yaml").exists():
            config_format = "application.yaml (YAML — use YAML syntax for config changes)"

    print(f"\n📋 Planning Agent: {args.module_name}")
    print(f"   Input:  {research_path}")
    print(f"   Model:  {MODEL}")
    print(f"   🤖 Calling Claude...")

    client = anthropic.Anthropic(api_key=api_key)
    plan = ""
    with client.messages.stream(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=SYSTEM_PROMPT,
        messages=[{
            "role": "user",
            "content": USER_PROMPT.format(
                module_name=args.module_name,
                root_context=root_context,
                research_doc=research_doc,
                date=datetime.now().strftime("%Y-%m-%d"),
                config_format=config_format,
            )
        }]
    ) as stream:
        for chunk in stream.text_stream:
            plan += chunk
    plan_path = output_dir / "plan.md"
    plan_path.write_text(plan, encoding="utf-8")

    print(f"\n✅ Plan written to: {plan_path} — ready for automated implementation")

if __name__ == "__main__":
    main()
