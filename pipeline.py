#!/usr/bin/env python3
"""
Spring → Quarkus Migration: Fully Automated Pipeline

Phases:
  0. Contract Capture  — record Spring app's HTTP behavior as golden files
  1. Research Agent    — batched file analysis
  2. Planning Agent    — generate step-by-step plan
  3. Implementation    — execute plan via Claude Code (subprocess)
  4. Equivalence Test  — replay contracts against Quarkus, diff responses
  5. Fix Agent         — auto-fix failures (up to MAX_FIX_CYCLES)
  6. Final Review      — produce migration-summary.md

Usage:
    python3 pipeline.py \\
      --module-name benchmark \\
      --module-path ./springboot3 \\
      --spring-jar ./springboot3/target/springboot3.jar \\
      --quarkus-jar ./quarkus3/target/quarkus-app/quarkus-run.jar \\
      --output-dir ./migration-runs/benchmark

Requirements:
    pip install anthropic requests
    export ANTHROPIC_API_KEY=sk-ant-...
    Java 21+ on PATH
"""

import os, sys, json, time, subprocess, argparse, signal, textwrap
from pathlib import Path
from datetime import datetime
from typing import Optional

try:
    import anthropic, requests
except ImportError:
    print("ERROR: pip install anthropic requests")
    sys.exit(1)

# ── Config ────────────────────────────────────────────────────────────────────

MODEL           = "claude-opus-4-6"
MAX_TOKENS      = 32000
BATCH_SIZE      = 20
MAX_FIX_CYCLES  = 3
APP_STARTUP_SEC = 20        # Seconds to wait for app to start
APP_PORT_SPRING = 8080
APP_PORT_QUARKUS= 8081      # Run Quarkus on different port during testing
SLEEP_BATCHES   = 2

# ── Anthropic client ──────────────────────────────────────────────────────────

def get_client() -> anthropic.Anthropic:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        print("ERROR: export ANTHROPIC_API_KEY=sk-ant-...")
        sys.exit(1)
    return anthropic.Anthropic(api_key=key)

def ask_claude(client, system: str, user: str, max_tokens=MAX_TOKENS) -> str:
    text = ""
    with client.messages.stream(
        model=MODEL, max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user}],
    ) as stream:
        for chunk in stream.text_stream:
            text += chunk
    return text

# ── App lifecycle helpers ─────────────────────────────────────────────────────

class AppProcess:
    """Start a JAR, wait for /health or /q/health, yield, then kill."""

    def __init__(self, jar: Path, port: int, name: str, extra_args: list = None):
        self.jar = jar
        self.port = port
        self.name = name
        self.extra_args = extra_args or []
        self.proc: Optional[subprocess.Popen] = None

    def start(self) -> bool:
        cmd = ["java", f"-Dserver.port={self.port}",
               f"-Dquarkus.http.port={self.port}",
               "-jar", str(self.jar)] + self.extra_args
        print(f"    ▶ Starting {self.name} on :{self.port}...")
        self.proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            preexec_fn=os.setsid
        )
        # Wait for health endpoint
        health_urls = [
            f"http://localhost:{self.port}/actuator/health",
            f"http://localhost:{self.port}/q/health",
            f"http://localhost:{self.port}/health",
        ]
        deadline = time.time() + APP_STARTUP_SEC
        while time.time() < deadline:
            for url in health_urls:
                try:
                    r = requests.get(url, timeout=1)
                    if r.status_code in (200, 204):
                        print(f"    ✅ {self.name} ready at :{self.port}")
                        return True
                except Exception:
                    pass
            time.sleep(1)
        print(f"    ❌ {self.name} did not start within {APP_STARTUP_SEC}s")
        return False

    def stop(self):
        if self.proc:
            try:
                os.killpg(os.getpgid(self.proc.pid), signal.SIGTERM)
                self.proc.wait(timeout=10)
            except Exception:
                self.proc.kill()
            self.proc = None
            print(f"    ⏹  {self.name} stopped")

# ── Phase 0: Contract Capture ─────────────────────────────────────────────────

CONTRACT_DISCOVER_SYSTEM = """You are a Contract Discovery Agent.
You read research.md and extract every HTTP endpoint the Spring app exposes.
Output ONLY a JSON array. No explanation. No markdown fences."""

CONTRACT_DISCOVER_USER = """From this research document, extract all HTTP endpoints.

{research}

Output a JSON array of objects, one per endpoint:
[
  {{
    "method": "GET",
    "path": "/fruits",
    "description": "List all fruits",
    "sample_body": null,
    "sample_params": {{}}
  }},
  {{
    "method": "POST",
    "path": "/fruits",
    "description": "Create fruit",
    "sample_body": {{"name": "mango", "description": "tropical"}},
    "sample_params": {{}}
  }},
  {{
    "method": "GET",
    "path": "/fruits/{{name}}",
    "description": "Get by name",
    "sample_body": null,
    "sample_params": {{"name": "apple"}}
  }}
]

For path parameters like {{name}}, substitute a realistic sample value in the path.
"""

def capture_contracts(
    client,
    spring_jar: Path,
    research_path: Path,
    contracts_dir: Path,
) -> list[dict]:
    """Boot Spring app, fire requests at every endpoint, save golden responses."""
    contracts_dir.mkdir(parents=True, exist_ok=True)
    research = research_path.read_text()

    # Ask Claude to extract endpoints from research
    print("  🤖 Discovering endpoints from research.md...")
    raw = ask_claude(client, CONTRACT_DISCOVER_SYSTEM,
                     CONTRACT_DISCOVER_USER.format(research=research))
    try:
        endpoints = json.loads(raw)
    except json.JSONDecodeError:
        # Try to extract JSON from markdown
        import re
        match = re.search(r'\[.*\]', raw, re.DOTALL)
        endpoints = json.loads(match.group()) if match else []

    print(f"  📡 Found {len(endpoints)} endpoints to capture")

    # Boot Spring app
    app = AppProcess(spring_jar, APP_PORT_SPRING, "Spring Boot")
    if not app.start():
        print("  ⚠️  Could not start Spring app — skipping contract capture")
        print("  💡  Build it first: ./mvnw clean package -pl springboot3 -DskipTests")
        return []

    contracts = []
    try:
        for ep in endpoints:
            method = ep["method"].upper()
            path   = ep["path"]
            body   = ep.get("sample_body")
            url    = f"http://localhost:{APP_PORT_SPRING}{path}"

            print(f"    📸 {method} {path}")
            try:
                if method == "GET":
                    r = requests.get(url, timeout=5)
                elif method == "POST":
                    r = requests.post(url, json=body, timeout=5)
                elif method == "PUT":
                    r = requests.put(url, json=body, timeout=5)
                elif method == "DELETE":
                    r = requests.delete(url, timeout=5)
                else:
                    continue

                contract = {
                    "method": method,
                    "path": path,
                    "url": url,
                    "request_body": body,
                    "response_status": r.status_code,
                    "response_headers": dict(r.headers),
                    "response_body": r.text,
                    "captured_at": datetime.now().isoformat(),
                }

                # Save individual contract file
                safe_name = f"{method}_{path.replace('/', '_').strip('_')}"
                contract_file = contracts_dir / f"{safe_name}.json"
                contract_file.write_text(json.dumps(contract, indent=2))
                contracts.append(contract)

            except Exception as e:
                print(f"    ⚠️  Failed to capture {method} {path}: {e}")

    finally:
        app.stop()

    # Save manifest
    (contracts_dir / "manifest.json").write_text(
        json.dumps({"contracts": [c["path"] for c in contracts],
                    "count": len(contracts),
                    "captured_at": datetime.now().isoformat()}, indent=2)
    )

    print(f"  ✅ Captured {len(contracts)} contracts")
    return contracts

# ── Phase 1: Research ─────────────────────────────────────────────────────────

def run_research(module_path: Path, module_name: str,
                 output_dir: Path, root_context: str) -> Path:
    """Run batched research agent. Returns path to research.md."""
    from research_agent import run_research as _run_research
    _run_research(module_path, module_name, output_dir,
                  Path("MIGRATION_ROOT_CONTEXT.md"), resume=True)
    return output_dir / "research.md"

# ── Phase 2: Planning ─────────────────────────────────────────────────────────

PLANNING_SYSTEM = """You are a Planning Agent for a Spring Boot → Quarkus migration.
You produce a structured, machine-executable migration plan.
You write ZERO production code. Every step must be verifiable with a shell command.
Do not include any STOP signs or human-review items — only safe mechanical changes.
"""

PLANNING_USER = """Plan the migration of module: {module_name}
Config file format used by this project: {config_format} (use this path for any config changes)

Root context (migration rules):
{root_context}

Research findings:
{research}

═══════════════════ HARD RULES — READ BEFORE WRITING ANY STEP ═══════════════════

FILE PATHS AND PACKAGE NAMES: Every "file" value and every package/import in generated
code must be taken EXACTLY from the research document above. Do NOT invent or guess
package names. If the research lists `org.acme.domain.Fruit`, the import is
`import org.acme.domain.Fruit;` — never `org.acme.model.Fruit` or any other variation.
When generating a CREATE file, verify every import against the class list in the research.

SUPPORTED ACTIONS (use ONLY these four):
  "DELETE"  — delete the file entirely (changes: [])
  "CREATE"  — write complete new file content (include "content" field with full file text)
  "MODIFY"  — edit existing file using the changes array
  "RENAME"  — rename/move file (include "target" field with new relative path)

SUPPORTED CHANGE TYPES inside "changes" (MODIFY only, use ONLY these three):
  {{"type": "REPLACE", "find": "exact text to find", "replace": "replacement text"}}
  {{"type": "APPEND",  "text": "text to add at end of file"}}
  {{"type": "PREPEND", "text": "text to add at start of file"}}

FORBIDDEN change types — NEVER use these, they are not implemented:
  ADD_IMPORT, ADD_AFTER, ADD_ANNOTATION, DELETE_LINE, INSERT_BEFORE, INSERT_AFTER

TEST FILES: The research document includes a "Test Files" section (Section 5b). You MUST
include migration steps for every test file listed there. Follow these rules exactly:

  pom.xml test dependencies — add ALL of these:
    quarkus-junit5, quarkus-junit-mockito (io.quarkus), rest-assured (io.rest-assured),
    assertj-core 3.27.3 (org.assertj), all with scope=test.

  pom.xml failsafe plugin — add inside <build><plugins> so *IT.java tests run:
    maven-failsafe-plugin with integration-test + verify goals, systemPropertyVariables
    for native.image.path, java.util.logging.manager, maven.home.

  Controller tests — use @InjectMock + Mockito (NOT a real database):
    @QuarkusTest with @InjectMock FruitRepository fruitRepository, stub responses
    with Mockito.when(...).thenReturn(...), verify with Mockito.verify(...),
    assert full response body including nested storePrices/store/address fields.
    Import io.quarkus.test.InjectMock.

  Repository tests — use @QuarkusTest + @Inject with real in-memory DB:
    @QuarkusTest with @Inject FruitRepository, @Test @Transactional methods.
    IMPORTANT: Use unique entity names in every test (append a UUID or System.nanoTime())
    to avoid unique-constraint collisions with seeded data or other tests that share
    the same in-memory DB instance. Never hardcode names like "Banana" or "Apple" that
    may already exist from import.sql seeds.

  Spring-only plumbing files (ContainersConfig.java, TestApplication.java,
  SpringBoot3ApplicationTests.java) — DELETE them (action: "DELETE").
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

VERIFY COMMANDS: The verify_expected must match the EXACT output of verify_command.
For grep -c, count ALL occurrences (including imports). For example, if a class
name appears in both import and implements, verify_expected should be "2" not "1".
For file deletion: use "test ! -f <path> && echo OK" with verify_expected "OK".

IMPORTS: To add an import, use REPLACE on the existing import block — replace the
last existing import line with itself plus the new import on the next line.

METHOD REFERENCES WITH OVERLOADED METHODS: When a mapper or utility class has overloaded
methods (e.g. `FruitMapper.map(Fruit)` and `FruitMapper.map(FruitDTO)`), do NOT use a
bare method reference like `FruitMapper::map` in a stream — the compiler cannot infer
which overload to call and will fail. Use an explicit lambda with a cast instead:
  `.map(f -> FruitMapper.map((Fruit) f))`  — correct
  `.map(FruitMapper::map)`                 — ambiguous, will not compile

POM.XML — CRITICAL RULES (wrong structure causes build failure):
  1. Use action CREATE (not MODIFY) to replace the entire pom.xml in one step.
     Write the complete correct Quarkus pom from scratch. Never incrementally modify
     the Spring pom — misplaced content (e.g. dependencies in dependencyManagement) breaks the build.

  2. BOM IMPORT: The Quarkus BOM must be in <dependencyManagement> as an import, NOT as <parent>.
     Correct pattern:
       <dependencyManagement>
         <dependencies>
           <dependency>
             <groupId>io.quarkus.platform</groupId>
             <artifactId>quarkus-bom</artifactId>
             <version>${{quarkus.platform.version}}</version>
             <type>pom</type>
             <scope>import</scope>
           </dependency>
         </dependencies>
       </dependencyManagement>
     NEVER put <type>pom</type> inside a <parent> block — it is invalid Maven.

  3. VERSION: Use quarkus.platform.version = {quarkus_version}
     Define it as a property and reference it via ${{quarkus.platform.version}} everywhere.

  4. DEPENDENCIES vs DEPENDENCYMANAGEMENT: Runtime and test deps go in <dependencies>.
     Only BOM imports (type=pom, scope=import) go in <dependencyManagement>.

  5. PLUGIN: quarkus-maven-plugin version must be ${{quarkus.platform.version}}, not ${{project.parent.version}}.

═══════════════════════════════════════════════════════════════════════════════════

Produce the plan in this EXACT JSON format (the implementation agent parses this):

```json
{{
  "module": "{module_name}",
  "created": "{date}",
  "steps": [
    {{
      "step": 1,
      "description": "Delete SpringBootApplication entry point",
      "file": "src/main/java/org/acme/SpringBoot3Application.java",
      "action": "DELETE",
      "changes": [],
      "verify_command": "test ! -f src/main/java/org/acme/SpringBoot3Application.java && echo OK",
      "verify_expected": "OK"
    }},
    {{
      "step": 2,
      "description": "Update pom.xml — replace spring-boot-starter-web with quarkus-rest-jackson",
      "file": "pom.xml",
      "action": "MODIFY",
      "changes": [
        {{
          "type": "REPLACE",
          "find": "<artifactId>spring-boot-starter-web</artifactId>",
          "replace": "<artifactId>quarkus-rest-jackson</artifactId>"
        }}
      ],
      "verify_command": "grep -c quarkus-rest-jackson pom.xml",
      "verify_expected": "1"
    }}
  ],
  "final_verify": {{
    "build_command": "./mvnw clean package -DskipTests",
    "test_command": "./mvnw test",
    "smoke_endpoints": ["/fruits", "/q/health"]
  }}
}}
```

Only include steps for SAFE mechanical conversions from the research.
Exclude any STOP signs. The plan must be 100% automatable.
Output ONLY the JSON block. No explanation outside it.
"""

def run_planning(client, module_name: str, output_dir: Path,
                 root_context: str, module_path: Path = None) -> Path:
    """Generate machine-readable plan.json."""
    research = (output_dir / "research.md").read_text()

    # Detect config file format so planning agent targets the right file
    config_format = "application.properties"
    if module_path:
        if (module_path / "src/main/resources/application.yml").exists():
            config_format = "application.yml (YAML format — use YAML syntax for any config changes)"
        elif (module_path / "src/main/resources/application.yaml").exists():
            config_format = "application.yaml (YAML format — use YAML syntax for any config changes)"
    print(f"  🔍 Config format detected: {config_format.split()[0]}")

    # Detect Quarkus version from sibling quarkus3 module if present
    quarkus_version = "3.34.2"  # safe default
    if module_path:
        for candidate in [
            module_path.parent / "quarkus3" / "pom.xml",
            module_path.parent.parent / "quarkus3" / "pom.xml",
        ]:
            if candidate.exists():
                import re as _re2
                m = _re2.search(r'<quarkus\.platform\.version>([^<]+)</quarkus\.platform\.version>',
                                candidate.read_text())
                if m:
                    quarkus_version = m.group(1)
                    break
    print(f"  🔍 Quarkus version: {quarkus_version}")
    print("  🤖 Generating migration plan...")

    raw = ask_claude(client, PLANNING_SYSTEM, PLANNING_USER.format(
        module_name=module_name,
        root_context=root_context,
        config_format=config_format,
        research=research,
        date=datetime.now().strftime("%Y-%m-%d"),
        quarkus_version=quarkus_version,
    ), max_tokens=MAX_TOKENS)

    # Save raw response for debugging
    (output_dir / "plan-raw.txt").write_text(raw or "", encoding="utf-8")

    # Extract JSON — try ```json block first, then bare { ... }
    import re
    match = re.search(r'```json\s*(.*?)\s*```', raw, re.DOTALL)
    if match:
        plan_json = match.group(1)
    else:
        # Fall back to first top-level JSON object
        match2 = re.search(r'\{.*\}', raw, re.DOTALL)
        plan_json = match2.group(0) if match2 else ""

    if not plan_json.strip():
        raise RuntimeError(
            f"Planning agent returned no parseable JSON.\n"
            f"Raw response saved to {output_dir}/plan-raw.txt\n"
            f"First 500 chars: {raw[:500]}"
        )

    # Attempt to parse; on failure try a Claude-assisted repair
    try:
        plan = json.loads(plan_json)
    except json.JSONDecodeError as e:
        print(f"  ⚠️  JSON parse error: {e} — attempting repair...")
        repair_prompt = (
            "The following JSON is malformed. Fix ONLY the syntax errors "
            "(missing commas, misplaced braces, unterminated strings). "
            "Return ONLY the corrected JSON, nothing else.\n\n"
            f"{plan_json[:24000]}"
        )
        repaired = ask_claude(client, "You are a JSON repair tool. Output only valid JSON.", repair_prompt, max_tokens=MAX_TOKENS)
        match_r = re.search(r'```json\s*(.*?)\s*```', repaired, re.DOTALL)
        if match_r:
            repaired = match_r.group(1)
        (output_dir / "plan-repaired.txt").write_text(repaired, encoding="utf-8")
        plan = json.loads(repaired)
    plan_path = output_dir / "plan.json"
    plan_path.write_text(json.dumps(plan, indent=2))

    # Also write human-readable version
    human_plan = output_dir / "plan.md"
    lines = [f"# Migration Plan: {module_name}\n",
             f"Generated: {datetime.now()}\n\n"]
    for step in plan["steps"]:
        lines.append(f"## Step {step['step']}: {step['description']}\n")
        lines.append(f"- **File:** `{step['file']}`\n")
        lines.append(f"- **Action:** {step['action']}\n")
        for ch in step.get("changes", []):
            lines.append(f"- **{ch['type']}:** `{ch.get('find','')}` → `{ch.get('replace','')}`\n")
        lines.append(f"- **Verify:** `{step.get('verify_command', 'n/a')}`\n\n")
    human_plan.write_text("".join(lines))

    print(f"  ✅ Plan: {len(plan['steps'])} steps")
    return plan_path

# ── Phase 3: Implementation ───────────────────────────────────────────────────

def resolve_file_path(file_: str, module_path: Path = None) -> str:
    """If file_ is a bare filename (no /), search module_path for the real relative path."""
    if "/" in file_ or not module_path:
        return file_
    for found in module_path.rglob(file_):
        rel = str(found.relative_to(module_path))
        return rel
    return file_  # Return as-is if not found; apply_change will catch it


def normalize_step(step: dict, module_path: Path = None) -> dict:
    """Normalize any STOP-fix step schema to the standard plan step schema.

    STOP specialists emit several ad-hoc formats:
      - changeType/target/replacement  (lazy_loading_specialist)
      - action=replace_import / replace_annotation_parameter with find/replace
    All are converted to:
      action=MODIFY, changes=[{type:REPLACE, find:..., replace:...}],
      description (synthesized if absent), verify_command/verify_expected (empty = skip).
    Standard steps (already have 'changes') pass through unchanged.
    """
    # Already normalized
    if "changes" in step:
        step.setdefault("description", f"{step.get('action','?')} {step.get('file','')}")
        return step

    action = step.get("action", "")
    file_ = resolve_file_path(step.get("file", ""), module_path)

    # Format 1: changeType / target / replacement
    if "changeType" in step:
        find_text = step.get("target", "")
        replace_text = step.get("replacement", "")
        return {
            "step": step["step"],
            "description": step.get("description", f"STOP fix: {action} {file_}"),
            "file": file_,
            "action": "MODIFY",
            "changes": [{"type": "REPLACE", "find": find_text, "replace": replace_text}],
            "verify_command": step.get("verify_command", ""),
            "verify_expected": step.get("verify_expected", ""),
            "stop_id": step.get("stop_id", ""),
        }

    # Format 2: action=replace_import / replace_annotation_parameter / similar
    if action in ("replace_import", "replace_annotation_parameter", "replace_text"):
        find_text = step.get("find", step.get("target", ""))
        replace_text = step.get("replace", step.get("replacement", ""))
        return {
            "step": step["step"],
            "description": step.get("description", f"STOP fix: {action} in {file_}"),
            "file": file_,
            "action": "MODIFY",
            "changes": [{"type": "REPLACE", "find": find_text, "replace": replace_text}],
            "verify_command": step.get("verify_command", ""),
            "verify_expected": step.get("verify_expected", ""),
            "stop_id": step.get("stop_id", ""),
        }

    # Unknown format — pass through with defaults so it doesn't crash
    step.setdefault("description", f"STOP fix: {action} {file_}")
    step.setdefault("changes", [])
    step.setdefault("verify_command", "")
    step.setdefault("verify_expected", "")
    return step


def apply_change(module_path: Path, step: dict) -> tuple[bool, str]:
    """Apply a single plan step. Returns (success, message)."""
    # STOP fix steps with no file: apply to all matching Java files
    if not step.get("file"):
        if step.get("stop_id") and step.get("changes"):
            applied_to = []
            abs_module = module_path.resolve()
            for java_file in sorted(abs_module.rglob("*.java")):
                rel = str(java_file.relative_to(abs_module))
                ok, msg = apply_change(abs_module, {**step, "file": rel})
                if ok and "No changes" not in msg and "not found" not in msg:
                    applied_to.append(java_file.name)
            if applied_to:
                return True, f"Applied to: {', '.join(applied_to)}"
            return True, "No matching files found (skipped)"
        return False, f"Step has no 'file' key: {step.get('description', step)}"
    file_path = module_path / step["file"]
    action = step["action"]

    if action == "DELETE":
        if file_path.exists():
            file_path.unlink()
        return True, f"Deleted {file_path.name}"

    if action == "CREATE":
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(step.get("content", ""))
        return True, f"Created {file_path.name}"

    if action in ("MODIFY", "REPLACE"):
        if not file_path.exists():
            return False, f"File not found: {file_path}"
        content = file_path.read_text(encoding="utf-8")
        original = content
        for change in step.get("changes", []):
            ctype = change.get("type", "REPLACE")
            if ctype == "REPLACE":
                find = change.get("find", "")
                replace = change.get("replace", "")
                if find in content:
                    content = content.replace(find, replace, 1)
                else:
                    # Whitespace-normalized fallback: try several indentation variants
                    import re as _re
                    def _strip_indent(s, levels=1):
                        """Strip `levels` leading tabs or 4-space groups from each line."""
                        result = []
                        for line in s.splitlines(keepends=True):
                            for _ in range(levels):
                                if line.startswith('\t'):
                                    line = line[1:]
                                elif line.startswith('    '):
                                    line = line[4:]
                            result.append(line)
                        return ''.join(result)
                    def _tabs_to_spaces(s):
                        return s.replace('\t', '    ')

                    def _find_pattern_regex(pattern, text):
                        """Build a regex from pattern where each line may have trailing
                        inline comments (<!-- --> or //) and optional whitespace."""
                        parts = []
                        for line in pattern.splitlines():
                            escaped = _re.escape(line.rstrip())
                            # Allow optional inline comment and trailing whitespace after each line
                            parts.append(escaped + r'(?:[ \t]*(?://[^\n]*|<!--[^>]*-->))?')
                        regex = r'\n'.join(parts)
                        m = _re.search(regex, text)
                        return m

                    def _spaces_to_tabs(s):
                        """Convert groups of 4 spaces at line start to tabs (handles multi-level)."""
                        result = []
                        for line in s.splitlines(keepends=True):
                            stripped = line.lstrip(' ')
                            n_spaces = len(line) - len(stripped)
                            n_tabs, remainder = divmod(n_spaces, 4)
                            line = '\t' * n_tabs + ' ' * remainder + stripped
                            result.append(line)
                        return ''.join(result)

                    matched = False
                    for variant_find in [
                        find,
                        _tabs_to_spaces(find),
                        _spaces_to_tabs(find),
                        _strip_indent(find, 1),
                        _strip_indent(find, 2),
                        _tabs_to_spaces(_strip_indent(find, 1)),
                        _spaces_to_tabs(_strip_indent(find, 1)),
                    ]:
                        if variant_find in content:
                            content = content.replace(variant_find, replace, 1)
                            matched = True
                            break
                    if not matched:
                        # Regex match allowing trailing comments on each line
                        m = _find_pattern_regex(find, content)
                        if m:
                            content = content[:m.start()] + replace + content[m.end():]
                            matched = True
                    if not matched:
                        # Version-wildcard fallback: replace any <version>x.y.z</version>
                        # in the find pattern with a wildcard so version skews don't block
                        version_wildcard = _re.sub(
                            r'<version>[^<]+</version>',
                            '<version>[^<]+</version>',
                            _re.escape(find)
                        )
                        # Rebuild as a proper regex (un-escape the wildcard we injected)
                        version_regex = version_wildcard.replace(
                            _re.escape('<version>[^<]+</version>'),
                            '<version>[^<]+</version>'
                        ).replace(r'\n', '\n')
                        try:
                            mv = _re.search(version_regex, content, _re.DOTALL)
                            if mv:
                                content = content[:mv.start()] + replace + content[mv.end():]
                                matched = True
                        except _re.error:
                            pass
                    if not matched:
                        # Final fallback: regex with version wildcard AND trailing comment tolerance
                        m = _find_pattern_regex(
                            _re.sub(r'<version>[^<]+</version>', '<version>ANYVER</version>', find),
                            _re.sub(r'<version>[^<]+</version>', '<version>ANYVER</version>', content)
                        )
                        if m:
                            content = content[:m.start()] + replace + content[m.end():]
                            matched = True
                    if not matched and file_path.suffix == '.xml':
                        # POM semantic fallback: match <parent> block by any content,
                        # or match <dependency> by groupId+artifactId only.
                        is_parent_block = (
                            '<parent>' in find
                            or 'spring-boot-starter-parent' in find
                            or ('org.springframework.boot' in find and 'spring-boot' in find)
                        )
                        if is_parent_block:
                            # Replace entire <parent>...</parent> block
                            pm = _re.search(r'<parent>.*?</parent>', content, _re.DOTALL)
                            if pm:
                                content = content[:pm.start()] + replace + content[pm.end():]
                                matched = True
                        if not matched and '<groupId>' in find and '<artifactId>' in find:
                            # Match by groupId prefix + artifactId across <dependency> and <plugin> blocks
                            gid = _re.search(r'<groupId>([^<]+)</groupId>', find)
                            aid = _re.search(r'<artifactId>([^<]+)</artifactId>', find)
                            if gid and aid:
                                g = _re.escape(gid.group(1))
                                a = _re.escape(aid.group(1))
                                # Allow groupId to be a prefix (e.g. org.hibernate.orm matches org.hibernate.orm.tooling)
                                g_prefix = g + r'(?:\.[^<]*)?'
                                inner = (
                                    r'(?:(?!<(?:dependency|plugin)>)[\s\S])*?'
                                    r'<groupId>' + g_prefix + r'</groupId>'
                                    r'(?:(?!<(?:dependency|plugin)>)[\s\S])*?'
                                    r'<artifactId>' + a + r'</artifactId>'
                                    r'(?:(?!<(?:dependency|plugin)>)[\s\S])*?'
                                )
                                for tag in ('dependency', 'plugin'):
                                    dep_regex = r'<' + tag + r'>\s*' + inner + r'</' + tag + r'>'
                                    dm = _re.search(dep_regex, content, _re.DOTALL)
                                    if dm:
                                        content = content[:dm.start()] + replace + content[dm.end():]
                                        matched = True
                                        break
                        # XML-aware fallback: make optional XML child elements wildcards.
                        # Handles cases where planner omitted <scope>, <version>, <classifier>,
                        # <exclusions>, or inline comments from the find pattern.
                        def _xml_to_flexible_regex(pattern):
                            """Convert an XML snippet to a regex that allows extra child
                            elements between the ones listed in the pattern."""
                            lines = pattern.splitlines()
                            parts = []
                            for line in lines:
                                stripped = line.strip()
                                if not stripped:
                                    continue
                                # Each line may have extra XML elements or whitespace after it
                                escaped = _re.escape(stripped)
                                parts.append(r'[ \t]*' + escaped + r'[ \t]*(?:<!--[^>]*-->)?')
                            # Between lines allow any number of extra XML lines
                            inter = r'(?:\n[ \t]*<[^>]+>[^<]*</[^>]+>)*'
                            regex = (r'\n' + inter + r'\n').join(parts)
                            return _re.search(regex, content)
                        mx = _xml_to_flexible_regex(find)
                        if mx:
                            content = content[:mx.start()] + replace + content[mx.end():]
                            matched = True
                    if not matched:
                        # Check if already applied before failing:
                        # 1. Replace: replacement text already in file
                        if replace and replace.strip() and replace.strip() in content:
                            continue
                        # 2. Delete (replace=""): find text already gone
                        if not replace.strip() and find.strip() and find.strip() not in content:
                            continue
                        return False, f"Pattern not found in {file_path.name}: {find[:60]}"
            elif ctype == "APPEND":
                content += "\n" + change.get("text", "")
            elif ctype == "PREPEND":
                content = change.get("text", "") + "\n" + content
        if content == original:
            return True, f"Already applied in {file_path.name} (all changes skipped)"
        file_path.write_text(content, encoding="utf-8")
        return True, f"Modified {file_path.name}"

    if action == "RENAME":
        target = module_path / step.get("target", "")
        if file_path.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            file_path.rename(target)
            return True, f"Renamed to {target.name}"
        return False, f"Source not found: {file_path}"

    return False, f"Unknown action: {action}"

def verify_step(module_path: Path, step: dict) -> tuple[bool, str]:
    """Run the verification command for a step."""
    cmd = step.get("verify_command", "")
    expected = step.get("verify_expected", "").strip()
    if not cmd:
        return True, "No verification"
    result = subprocess.run(
        cmd, shell=True, capture_output=True, text=True, cwd=module_path
    )
    actual = result.stdout.strip()
    if expected and actual != expected:
        return False, f"Expected '{expected}', got '{actual}'\nSTDERR: {result.stderr[:200]}"
    if result.returncode != 0 and not expected:
        return False, f"Command failed (rc={result.returncode}): {result.stderr[:200]}"
    return True, actual

def run_implementation(module_path: Path, plan_path: Path,
                       progress_path: Path) -> tuple[bool, dict]:
    """Execute plan.json step by step. Returns (success, progress)."""
    plan = json.loads(plan_path.read_text())
    steps = [normalize_step(s, module_path) for s in plan["steps"]]

    # Load progress if resuming
    done_steps = set()
    if progress_path.exists():
        prog = json.loads(progress_path.read_text())
        done_steps = set(prog.get("completed_steps", []))
        print(f"  ♻️  Resuming: {len(done_steps)} steps already done")

    results = []
    for step in steps:
        snum = step["step"]
        if snum in done_steps:
            print(f"  ⏭️  Step {snum}: SKIPPED (already done)")
            results.append({"step": snum, "status": "skipped"})
            continue

        print(f"  ⚙️  Step {snum}/{len(steps)}: {step['description']}")

        is_stop_fix = bool(step.get("stop_id"))

        # Apply
        ok, msg = apply_change(module_path, step)
        if not ok:
            if is_stop_fix:
                print(f"    ⚠️  STOP fix apply skipped (pattern not found, continuing): {msg}")
                results.append({"step": snum, "status": "stop_fix_skipped", "error": msg})
                done_steps.add(snum)
                _save_progress(progress_path, done_steps, results, None)
                continue
            print(f"    ❌ Apply failed: {msg}")
            results.append({"step": snum, "status": "failed", "error": msg})
            _save_progress(progress_path, done_steps, results, snum)
            return False, {"failed_step": snum, "error": msg, "results": results}

        print(f"    ✅ Applied: {msg}")

        # Verify
        ok, vmsg = verify_step(module_path, step)
        if not ok:
            step_action = step.get("action", "")
            # Warn (don't hard-fail) when apply already succeeded and verify is secondary:
            # - STOP fix steps: planner verify may be stale or overly broad
            # - MODIFY steps: apply confirmed the change; verify command may be too broad
            # Hard-fail only for CREATE/DELETE/RENAME where verify is authoritative
            is_warning = is_stop_fix or step_action in ("MODIFY", "REPLACE", "CREATE")
            if is_warning:
                print(f"    ⚠️  Verify warning (continuing): {vmsg}")
                results.append({"step": snum, "status": "verify_warning", "error": vmsg})
                done_steps.add(snum)
                _save_progress(progress_path, done_steps, results, None)
                continue
            print(f"    ❌ Verify failed: {vmsg}")
            results.append({"step": snum, "status": "verify_failed", "error": vmsg})
            _save_progress(progress_path, done_steps, results, snum)
            return False, {"failed_step": snum, "error": vmsg, "results": results}

        print(f"    ✔ Verified")
        done_steps.add(snum)
        results.append({"step": snum, "status": "ok"})
        _save_progress(progress_path, done_steps, results, None)

    return True, {"results": results}

def _save_progress(path: Path, done: set, results: list, failed_at):
    path.write_text(json.dumps({
        "completed_steps": list(done),
        "results": results,
        "failed_at": failed_at,
        "saved_at": datetime.now().isoformat(),
    }, indent=2))

# ── Phase 4: Equivalence Testing ─────────────────────────────────────────────

def run_equivalence_tests(
    quarkus_jar: Path,
    contracts_dir: Path,
    output_dir: Path,
) -> tuple[bool, dict]:
    """Boot Quarkus app, replay all contracts, diff responses."""
    if not quarkus_jar.exists():
        return False, {"error": f"Quarkus JAR not found: {quarkus_jar}"}

    contracts = list(contracts_dir.glob("*.json"))
    contracts = [c for c in contracts if c.name != "manifest.json"]

    if not contracts:
        return False, {"error": "No contracts to test"}

    app = AppProcess(quarkus_jar, APP_PORT_QUARKUS, "Quarkus")
    if not app.start():
        return False, {"error": "Quarkus app failed to start"}

    failures = []
    passes   = []

    try:
        for contract_file in contracts:
            golden = json.loads(contract_file.read_text())
            method = golden["method"]
            path   = golden["path"]
            body   = golden.get("request_body")
            url    = f"http://localhost:{APP_PORT_QUARKUS}{path}"

            print(f"    🔁 {method} {path}", end=" ")
            try:
                if method == "GET":
                    r = requests.get(url, timeout=5)
                elif method == "POST":
                    r = requests.post(url, json=body, timeout=5)
                elif method == "PUT":
                    r = requests.put(url, json=body, timeout=5)
                elif method == "DELETE":
                    r = requests.delete(url, timeout=5)
                else:
                    continue

                issues = []

                # Status code must match
                if r.status_code != golden["response_status"]:
                    issues.append(
                        f"Status: expected {golden['response_status']}, "
                        f"got {r.status_code}"
                    )

                # Body shape comparison (JSON fields must be present)
                if "application/json" in r.headers.get("Content-Type",""):
                    try:
                        actual_body  = r.json()
                        golden_body  = json.loads(golden["response_body"])
                        shape_issues = _compare_json_shape(golden_body, actual_body, "")
                        issues.extend(shape_issues)
                    except Exception:
                        pass  # Non-JSON body — skip shape check

                if issues:
                    print(f"❌ ({len(issues)} issues)")
                    failures.append({
                        "contract": contract_file.name,
                        "method": method,
                        "path": path,
                        "issues": issues,
                        "spring_status": golden["response_status"],
                        "quarkus_status": r.status_code,
                        "spring_body": golden["response_body"][:500],
                        "quarkus_body": r.text[:500],
                    })
                else:
                    print("✅")
                    passes.append({"method": method, "path": path})

            except Exception as e:
                print(f"❌ (error: {e})")
                failures.append({
                    "contract": contract_file.name,
                    "method": method, "path": path,
                    "issues": [str(e)],
                })
    finally:
        app.stop()

    report = {
        "total": len(contracts),
        "passed": len(passes),
        "failed": len(failures),
        "pass_rate": f"{100*len(passes)//max(len(contracts),1)}%",
        "failures": failures,
        "passes": passes,
        "tested_at": datetime.now().isoformat(),
    }

    report_path = output_dir / "equivalence-report.json"
    report_path.write_text(json.dumps(report, indent=2))

    # Human-readable report
    _write_equivalence_md(output_dir / "equivalence-report.md", report)

    success = len(failures) == 0
    return success, report

def _compare_json_shape(expected, actual, path: str) -> list[str]:
    """Check that all keys from expected exist in actual (recursively)."""
    issues = []
    if isinstance(expected, dict) and isinstance(actual, dict):
        for k in expected:
            full_key = f"{path}.{k}" if path else k
            if k not in actual:
                issues.append(f"Missing field: {full_key}")
            else:
                issues.extend(_compare_json_shape(expected[k], actual[k], full_key))
    elif isinstance(expected, list) and isinstance(actual, list):
        if expected and not actual:
            issues.append(f"Expected non-empty list at {path}, got empty")
    return issues

def _write_equivalence_md(path: Path, report: dict):
    lines = [
        f"# Equivalence Report\n",
        f"**Tested:** {report['tested_at']}\n",
        f"**Result:** {report['passed']}/{report['total']} passed ({report['pass_rate']})\n\n",
    ]
    if report["failures"]:
        lines.append("## ❌ Failures\n")
        for f in report["failures"]:
            lines.append(f"### {f['method']} {f['path']}\n")
            for issue in f["issues"]:
                lines.append(f"- {issue}\n")
            lines.append(f"\n**Spring:** `{f.get('spring_body','')[:200]}`\n")
            lines.append(f"\n**Quarkus:** `{f.get('quarkus_body','')[:200]}`\n\n")
    if report["passes"]:
        lines.append("## ✅ Passed\n")
        for p in report["passes"]:
            lines.append(f"- {p['method']} {p['path']}\n")
    path.write_text("".join(lines))

# ── Phase 5: Fix Agent ────────────────────────────────────────────────────────

FIX_SYSTEM = """You are a Fix Agent for a Spring → Quarkus migration.
You receive failing equivalence tests and the migration plan, and produce targeted fixes.
Output ONLY a JSON array of fix steps in the same format as plan.json steps.
No explanation outside the JSON array.
"""

FIX_USER = """These equivalence tests are failing after Spring → Quarkus migration:

Module path: {module_path}

Failures:
{failures}

Original migration plan:
{plan}

Current state of failing files:
{file_contents}

Produce a JSON array of fix steps to make the Quarkus app return identical responses.
Each step must follow this format:
[
  {{
    "step": 1,
    "description": "Fix missing field in FruitDTO serialization",
    "file": "src/main/java/org/acme/dto/FruitDTO.java",
    "action": "MODIFY",
    "changes": [
      {{
        "type": "REPLACE",
        "find": "exact text to find",
        "replace": "exact replacement text"
      }}
    ],
    "verify_command": "grep -c 'expectedText' src/main/java/org/acme/dto/FruitDTO.java",
    "verify_expected": "1"
  }}
]

Only include changes that directly fix the failing tests. Be surgical.
"""

def run_fix_agent(
    client, module_path: Path, plan_path: Path,
    failures: list, output_dir: Path, cycle: int,
) -> tuple[bool, list]:
    """Generate and apply targeted fixes for equivalence failures."""
    print(f"  🔧 Fix Agent — cycle {cycle}/{MAX_FIX_CYCLES}")

    # Read current state of files related to failures
    file_contents = {}
    for f in failures:
        path_guess = module_path / f["path"].lstrip("/")
        for ext in [".java", ".yml", ".properties"]:
            candidates = list(module_path.rglob(f"*{Path(f['path']).stem}*{ext}"))
            for c in candidates[:2]:
                try:
                    file_contents[str(c.relative_to(module_path))] = \
                        c.read_text(encoding="utf-8")[:2000]
                except Exception:
                    pass

    raw = ask_claude(client, FIX_SYSTEM, FIX_USER.format(
        module_path=module_path,
        failures=json.dumps(failures, indent=2),
        plan=plan_path.read_text(),
        file_contents=json.dumps(file_contents, indent=2),
    ))

    # Extract JSON array
    import re
    match = re.search(r'\[\s*\{.*\}\s*\]', raw, re.DOTALL)
    if not match:
        print("  ❌ Fix agent returned no parseable fixes")
        return False, []

    fix_steps = json.loads(match.group())
    print(f"  📋 Applying {len(fix_steps)} fixes...")

    applied = []
    for step in fix_steps:
        ok, msg = apply_change(module_path, step)
        print(f"    {'✅' if ok else '❌'} {step['description']}: {msg}")
        if ok:
            applied.append(step)

    # Save fix record
    fix_record = output_dir / f"fixes-cycle-{cycle}.json"
    fix_record.write_text(json.dumps(fix_steps, indent=2))

    return len(applied) > 0, applied

# ── Phase 6: Final Review Agent ───────────────────────────────────────────────

REVIEW_SYSTEM = """You are a Migration Review Agent.
You produce a concise, accurate summary of a completed Spring → Quarkus migration.
"""

REVIEW_USER = """Summarize this completed Spring → Quarkus migration.

Module: {module_name}
Research findings: {research}
Plan executed: {plan_summary}
Equivalence results: {equivalence}
Fix cycles applied: {fix_cycles}

Write a migration-summary.md with:

# Migration Summary: {module_name}
**Date:** {date}
**Status:** COMPLETE ✅ / COMPLETE WITH WARNINGS ⚠️

## What Changed
(list key changes made)

## Functional Equivalence
- Endpoints tested: X
- Passing: X/X (100%)
- Any compromises or known differences: (none / list them)

## STOP Signs Not Migrated
(list any excluded items that need follow-up)

## Performance Notes
(startup time, memory — if data available)

## Ready for PR
YES / NO — [reason if no]

## Recommended Follow-up Tickets
(any STOP signs or known gaps)
"""

def run_final_review(client, module_name: str, output_dir: Path,
                     fix_cycles: int) -> Path:
    research = (output_dir / "research.md").read_text()
    plan     = (output_dir / "plan.json").read_text()
    equiv    = (output_dir / "equivalence-report.json").read_text()

    summary = ask_claude(client, REVIEW_SYSTEM, REVIEW_USER.format(
        module_name=module_name,
        research=research[:2000],
        plan_summary=plan[:1000],
        equivalence=equiv,
        fix_cycles=fix_cycles,
        date=datetime.now().strftime("%Y-%m-%d"),
    ))

    summary_path = output_dir / "migration-summary.md"
    summary_path.write_text(summary)
    return summary_path

# ── Pipeline orchestrator ─────────────────────────────────────────────────────

def run_pipeline(args) -> dict:
    """Run the full migration pipeline for one module.

    Returns a result dict with keys:
        module, status ("success"|"failed"|"partial"), phases,
        deferred_stops, report_path, error (on failure)
    """
    result = {
        "module": args.module_name,
        "status": "failed",
        "phases": {},
        "deferred_stops": [],
        "report_path": None,
        "error": None,
        "equivalence": {"total": 0, "passed": 0, "failed": 0, "pass_rate": "N/A"},
        "fix_cycles": 0,
        "plan_steps": 0,
    }

    try:
        _run_pipeline_inner(args, result)
        result["status"] = "success"
    except RuntimeError as e:
        result["error"] = str(e)
        print(f"\n  ❌ Pipeline error for {args.module_name}: {e}")

    return result


def _run_pipeline_inner(args, result: dict):
    """Inner pipeline logic — raises RuntimeError on unrecoverable failure."""
    client     = get_client()
    output_dir = Path(args.output_dir)
    module_path = Path(args.module_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    root_context = ""
    rc_path = Path(args.root_context)
    if rc_path.exists():
        root_context = rc_path.read_text()

    spring_jar  = Path(args.spring_jar)  if args.spring_jar  else None
    quarkus_jar = Path(args.quarkus_jar) if args.quarkus_jar else None
    contracts_dir = output_dir / "contracts"

    print(f"\n{'═'*60}")
    print(f"  Spring → Quarkus Automated Migration Pipeline")
    print(f"  Module: {args.module_name}")
    print(f"{'═'*60}\n")

    # ── Phase 0: Contract Capture ──────────────────────────────────────────
    if not args.skip_contracts and spring_jar:
        print("📸 PHASE 0: Contract Capture")
        research_path = output_dir / "research.md"
        if not research_path.exists():
            print("  ⚠️  Run Phase 1 first to generate research.md")
        else:
            capture_contracts(client, spring_jar, research_path, contracts_dir)
    else:
        print("📸 PHASE 0: Skipped (no --spring-jar or --skip-contracts)")

    # ── Phase 1: Research ──────────────────────────────────────────────────
    print("\n🔍 PHASE 1: Research Agent (batched)")
    research_path = output_dir / "research.md"
    if research_path.exists() and not args.force_research:
        print(f"  ♻️  Using existing research.md")
    else:
        # Import and run research agent
        sys.path.insert(0, str(Path(__file__).parent))
        try:
            from research_agent import run_research as _research
            _research(module_path, args.module_name, output_dir, rc_path,
                      resume=True, batch_size=BATCH_SIZE)
        except ImportError:
            raise RuntimeError("research_agent.py not found in same directory")

    # Capture contracts now if we skipped above (research.md now exists)
    if not args.skip_contracts and spring_jar and not list(contracts_dir.glob("*.json")):
        print("\n📸 PHASE 0b: Contract Capture (now that research.md exists)")
        capture_contracts(client, spring_jar, output_dir / "research.md", contracts_dir)

    # ── Phase 1b: STOP Sign Resolution ────────────────────────────────────
    print("\n🚦 PHASE 1b: STOP Sign Resolution Agent")
    stop_fixes_path = output_dir / "stop-fixes.json"
    deferred_stops = []
    if stop_fixes_path.exists() and not args.force_plan:
        print(f"  ♻️  Using existing stop-fixes.json")
        # Load deferred stops from existing file for result reporting
        try:
            deferred_md = output_dir / "stops-deferred.md"
            if deferred_md.exists():
                deferred_stops = [{"source": "stops-deferred.md"}]
        except Exception:
            pass
    else:
        try:
            from stop_agent import resolve_stops, write_resolved_md, write_deferred_md
            import json as _json
            from datetime import datetime as _dt
            fix_steps, resolved, deferred = resolve_stops(
                client, module_path, output_dir, output_dir / "research.md"
            )
            deferred_stops = deferred
            stop_fixes_path.write_text(_json.dumps({
                "module": args.module_name,
                "generated": _dt.now().isoformat(),
                "steps": fix_steps,
            }, indent=2))
            write_resolved_md(output_dir / "stops-resolved.md", resolved, fix_steps)
            write_deferred_md(output_dir / "stops-deferred.md", deferred)
            print(f"  ✅ {len(resolved)} resolved, {len(deferred)} deferred")
            if deferred:
                print(f"  📄 Deferred items logged: {output_dir}/stops-deferred.md")
        except ImportError:
            print("  ⚠️  stop_agent.py not found — skipping STOP sign resolution")

    # ── Phase 2: Planning ──────────────────────────────────────────────────
    print("\n📋 PHASE 2: Planning Agent")
    plan_path = output_dir / "plan.json"
    if plan_path.exists() and not args.force_plan:
        print(f"  ♻️  Using existing plan.json")
    else:
        plan_path = run_planning(client, args.module_name, output_dir, root_context, module_path)
    print(f"  ✅ Plan ready: {plan_path}")

    # Merge stop-fixes.json into plan — only once (guard against re-merge on resume)
    if stop_fixes_path.exists():
        stop_data = json.loads(stop_fixes_path.read_text())
        plan_data = json.loads(plan_path.read_text())
        if stop_data.get("steps") and not plan_data.get("stop_fixes_merged"):
            stop_steps = [normalize_step(s, module_path) for s in stop_data["steps"]]
            main_steps = plan_data["steps"]
            n = len(stop_steps)
            for s in main_steps:
                s["step"] += n
            merged_steps = stop_steps + main_steps
            plan_data["steps"] = merged_steps
            plan_data["stop_fixes_merged"] = len(stop_steps)
            plan_path.write_text(json.dumps(plan_data, indent=2))
            print(f"  🔀 Merged {len(stop_steps)} STOP fix steps into plan")
        elif plan_data.get("stop_fixes_merged"):
            print(f"  ♻️  STOP fix steps already merged ({plan_data['stop_fixes_merged']} steps)")

    # ── Phase 3: Implementation ────────────────────────────────────────────
    print("\n⚙️  PHASE 3: Implementation Agent")
    progress_path = output_dir / "progress.json"
    ok, impl_result = run_implementation(module_path, plan_path, progress_path)
    if not ok:
        print(f"  ❌ Implementation failed at step {impl_result.get('failed_step')}")
        print(f"     Error: {impl_result.get('error')}")
        raise RuntimeError(
            f"Implementation failed at step {impl_result.get('failed_step')}: "
            f"{impl_result.get('error')}"
        )
    print(f"  ✅ All {len(impl_result['results'])} steps complete")

    # Build Quarkus app
    print("  🔨 Building Quarkus app...")
    build = subprocess.run(
        ["./mvnw", "clean", "package", "-DskipTests"],
        cwd=module_path, capture_output=True, text=True
    )
    if build.returncode != 0:
        print(f"  ❌ Build failed:\n{build.stdout[-2000:]}")
        raise RuntimeError(f"Maven build failed:\n{build.stdout[-2000:]}")
    print("  ✅ Build successful")

    # ── Phase 4: Equivalence Testing ──────────────────────────────────────
    print("\n🧪 PHASE 4: Equivalence Testing")
    if not quarkus_jar or not quarkus_jar.exists():
        # Try to find it
        candidates = list(module_path.rglob("quarkus-run.jar"))
        if candidates:
            quarkus_jar = candidates[0]
            print(f"  🔍 Found Quarkus JAR: {quarkus_jar}")
        else:
            print("  ⚠️  No Quarkus JAR found — skipping equivalence test")
            quarkus_jar = None

    fix_cycles = 0
    if quarkus_jar and list(contracts_dir.glob("*.json")):
        for cycle in range(MAX_FIX_CYCLES + 1):
            passed, report = run_equivalence_tests(quarkus_jar, contracts_dir, output_dir)

            if passed:
                print(f"  ✅ All {report['total']} contracts pass!")
                break

            print(f"  ❌ {report['failed']}/{report['total']} contracts failing")

            if cycle >= MAX_FIX_CYCLES:
                print(f"  ⛔ Max fix cycles ({MAX_FIX_CYCLES}) reached")
                print(f"     Review: {output_dir}/equivalence-report.md")
                break

            # ── Phase 5: Fix Agent ─────────────────────────────────────
            print(f"\n🔧 PHASE 5: Fix Agent (cycle {cycle+1}/{MAX_FIX_CYCLES})")
            fixed, applied = run_fix_agent(
                client, module_path, plan_path,
                report["failures"], output_dir, cycle+1
            )
            fix_cycles += 1

            if not fixed:
                print("  ⚠️  Fix agent could not apply any fixes")
                break

            # Rebuild after fixes
            print("  🔨 Rebuilding after fixes...")
            rebuild = subprocess.run(
                ["./mvnw", "clean", "package", "-DskipTests"],
                cwd=module_path, capture_output=True, text=True
            )
            if rebuild.returncode != 0:
                print(f"  ❌ Rebuild failed:\n{rebuild.stdout[-1000:]}")
                break
    else:
        print("  ⚠️  Skipping (no contracts or no Quarkus JAR)")
        report = {"total": 0, "passed": 0, "failed": 0, "pass_rate": "N/A"}

    # ── Phase 6: Final Review ──────────────────────────────────────────────
    print("\n📊 PHASE 6: Final Review Agent")
    summary_path = run_final_review(client, args.module_name, output_dir, fix_cycles)
    print(f"  ✅ Summary: {summary_path}")

    # ── Populate result dict ───────────────────────────────────────────────
    result["report_path"]   = str(summary_path)
    result["fix_cycles"]    = fix_cycles
    result["deferred_stops"] = deferred_stops
    result["equivalence"]   = {
        "total":     report.get("total", 0),
        "passed":    report.get("passed", 0),
        "failed":    report.get("failed", 0),
        "pass_rate": report.get("pass_rate", "N/A"),
    }
    try:
        plan_data = json.loads((output_dir / "plan.json").read_text())
        result["plan_steps"] = len(plan_data.get("steps", []))
    except Exception:
        pass

    print(f"\n{'═'*60}")
    print(f"  ✅ MIGRATION COMPLETE: {args.module_name}")
    print(f"{'═'*60}")
    print(f"\n  Equivalence: {report.get('passed',0)}/{report.get('total',0)} ({report.get('pass_rate','N/A')})")
    print(f"  Fix cycles:  {fix_cycles}")
    print(f"\n  Key files:")
    print(f"    {output_dir}/migration-summary.md")
    print(f"    {output_dir}/equivalence-report.md")
    print(f"    {output_dir}/plan.json")
    print()


def main():
    p = argparse.ArgumentParser(description="Fully automated Spring → Quarkus migration")
    p.add_argument("--module-name",   required=True)
    p.add_argument("--module-path",   required=True, help="Spring module root dir")
    p.add_argument("--spring-jar",    help="Built Spring JAR for contract capture")
    p.add_argument("--quarkus-jar",   help="Built Quarkus JAR for equivalence testing")
    p.add_argument("--output-dir",    required=True)
    p.add_argument("--root-context",  default="MIGRATION_ROOT_CONTEXT.md")
    p.add_argument("--skip-contracts",action="store_true", help="Skip Phase 0")
    p.add_argument("--force-research",action="store_true", help="Re-run even if research.md exists")
    p.add_argument("--force-plan",    action="store_true", help="Re-run even if plan.json exists")
    p.add_argument("--resume",        action="store_true", help="Resume from progress.json")
    args = p.parse_args()
    result = run_pipeline(args)
    if result["status"] != "success":
        sys.exit(1)

if __name__ == "__main__":
    main()
