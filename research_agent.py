#!/usr/bin/env python3
"""
Spring → Quarkus Migration: Automated Batched Research Agent

Scans all Java/XML/YAML files in a Spring module, processes them in batches
of 15 (respecting the 40% context rule), and merges all findings into a
single research.md with human-review STOP signs clearly flagged.

Usage:
    python3 research_agent.py \
        --module-path /path/to/springboot3/src/main/java/com/example \
        --module-name orders \
        --output-dir /path/to/migration-runs/orders \
        --root-context /path/to/MIGRATION_ROOT_CONTEXT.md

Requirements:
    pip install anthropic
    export ANTHROPIC_API_KEY=sk-ant-...
"""

import os
import sys
import json
import time
import argparse
import textwrap
from pathlib import Path
from datetime import datetime

try:
    import anthropic
except ImportError:
    print("ERROR: Run: pip install anthropic")
    sys.exit(1)

# ── Config ────────────────────────────────────────────────────────────────────

BATCH_SIZE = 20          # Files per context window
MODEL = "claude-opus-4-6"
MAX_TOKENS = 32000
SLEEP_BETWEEN_BATCHES = 2  # Seconds — avoids rate limits

# File extensions to include in research
INCLUDE_EXTENSIONS = {".java", ".yml", ".yaml", ".properties", ".xml"}

# Files/dirs to skip entirely (test sources are always included)
SKIP_PATTERNS = {
    "target", ".git", ".mvn", "node_modules",
}

# ── Prompts ───────────────────────────────────────────────────────────────────

BATCH_SYSTEM_PROMPT = """You are a Research Agent for a Spring Boot → Quarkus migration.
Your job is to read source files and extract migration-relevant facts.
You output structured markdown. You write zero production code.
You are processing batch {batch_num} of {total_batches} for module: {module_name}

RULES:
- Be concise. Facts only. No line-by-line summaries.
- Flag every STOP sign — do not attempt to resolve them.
- Only output the structured sections below. No preamble, no explanation.
- If a file has no migration-relevant content, skip it silently.
"""

BATCH_USER_PROMPT = """Analyze these {file_count} files from a Spring Boot module.

Root Context (migration rules):
{root_context}

Files to analyze:
{file_contents}

Output ONLY this markdown structure (no preamble):

## Batch {batch_num} Findings

### Controllers Found
| Class | Base Path | Method | HTTP | Path | Returns | Params |
|-------|-----------|--------|------|------|---------|--------|
(fill rows or write "none")

### Services Found
| Class | Annotations | Injected Deps | Key Operations |
|-------|-------------|---------------|----------------|
(fill rows or write "none")

### Repositories Found
| Interface/Class | Entity | Extends | Custom Methods | Has @Query | Lazy Associations |
|----------------|--------|---------|----------------|------------|------------------|
(fill rows or write "none")

### Entities Found
| Class | Table | Key | Lazy Fields | Cached? | Special |
|-------|-------|-----|-------------|---------|---------|
(fill rows or write "none")

### Config Found (application.yml/properties)
| Spring Key | Value | Quarkus Equivalent |
|------------|-------|--------------------|
(fill rows or write "none")

### SQL Init Files Found
| File | Spring Convention | Quarkus Action |
|------|-------------------|----------------|
(List any data.sql or schema.sql files found — these must be renamed to import.sql for Quarkus.
Write "none" if not present.)

### pom.xml Dependencies Found
| Artifact | Version | Quarkus Equivalent |
|----------|---------|-------------------|
(fill rows or write "none")

### Test Files Found
| File (relative path) | Type | Spring Test Deps Used | Action Needed |
|----------------------|------|-----------------------|---------------|
(For each file under src/test: list its path, whether it's a controller/repo/context test,
which Spring test annotations/classes it uses — e.g. @SpringBootTest, MockMvc, @DataJpaTest,
Testcontainers — and what the Quarkus equivalent migration action is.
Write "none" if no test files in this batch.)

### ⛔ STOP Signs Found
For each risk, write a bullet:
- **[TYPE]** in [Filename]: [what was found] → [why it blocks auto-migration]
(write "none" if clean)

### ✅ Safe Auto-Conversions
| File | Spring Pattern | Quarkus Target | Confidence |
|------|---------------|----------------|------------|
(fill rows or write "none")
"""

MERGE_SYSTEM_PROMPT = """You are a Research Merge Agent for a Spring Boot → Quarkus migration.
You receive multiple batch research documents and merge them into one clean, deduplicated research.md.
You write zero code. You only consolidate and organize findings.
"""

MERGE_USER_PROMPT = """Merge these {batch_count} batch research documents into one final research.md.

Module: {module_name}
Total files analyzed: {total_files}
Date: {date}

Batch documents:
{batch_docs}

Output the final merged document in EXACTLY this format:

# Spring → Quarkus Migration Research: {module_name}
**Date:** {date}
**Files analyzed:** {total_files}
**Batches processed:** {batch_count}

---

## 1. Entry Points (REST Controllers)
(Merged, deduplicated table from all batches)

## 2. Service Layer
(Merged, deduplicated table)

## 3. Persistence Layer
(Merged, deduplicated — group entities together with their associations)

## 4. Configuration (Non-Default Values Only)
(Merged, deduplicated table)

## 5. pom.xml Dependencies
(Merged, deduplicated table)

## 5a. SQL Init Files
| File | Spring Convention | Quarkus Action |
|------|-------------------|----------------|
(data.sql / schema.sql → rename to import.sql)

## 5b. Test Files
| File (relative path) | Type | Spring Test Deps Used | Action Needed |
|----------------------|------|-----------------------|---------------|
(All test files from all batches, deduplicated)

## 6. ⛔ STOP Signs — Human Decision Required
(All STOP signs from all batches, deduplicated, grouped by type)
- [ ] for each one as a checkbox

## 7. ✅ Safe Auto-Convert List
(All safe conversions from all batches, deduplicated)

## 8. Summary Statistics
- Controllers: X
- Services: X
- Repositories: X
- Entities: X
- STOP Signs: X
- Safe Auto-Conversions: X

---
*Generated by research_agent.py — Review Section 6 before starting Phase 2*
"""

# ── Helpers ───────────────────────────────────────────────────────────────────

def collect_files(module_path: Path) -> list[Path]:
    """Walk module path, collect relevant source files, skip test/target dirs."""
    files = []
    for root, dirs, filenames in os.walk(module_path):
        # Prune skip dirs in-place
        dirs[:] = [
            d for d in dirs
            if not any(skip in d for skip in SKIP_PATTERNS)
        ]
        for fname in filenames:
            fpath = Path(root) / fname
            if fpath.suffix in INCLUDE_EXTENSIONS:
                if not any(skip in str(fpath) for skip in SKIP_PATTERNS):
                    files.append(fpath)
    return sorted(files)


def read_file_safe(path: Path, max_chars: int = 8000) -> str:
    """Read file content, truncate if huge, return formatted block."""
    try:
        content = path.read_text(encoding="utf-8", errors="replace")
        if len(content) > max_chars:
            content = content[:max_chars] + f"\n... [truncated at {max_chars} chars]"
        return content
    except Exception as e:
        return f"[Could not read file: {e}]"


def build_file_contents_block(files: list[Path], module_path: Path) -> str:
    """Format a list of files into a single string for the prompt."""
    blocks = []
    for f in files:
        rel = f.relative_to(module_path)
        content = read_file_safe(f)
        blocks.append(f"### File: {rel}\n```\n{content}\n```")
    return "\n\n".join(blocks)


def chunk_list(lst: list, size: int) -> list[list]:
    return [lst[i:i+size] for i in range(0, len(lst), size)]


def call_claude(client: anthropic.Anthropic, system: str, user: str) -> str:
    """Call Claude API with streaming and return text response."""
    text = ""
    with client.messages.stream(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=system,
        messages=[{"role": "user", "content": user}],
    ) as stream:
        for chunk in stream.text_stream:
            text += chunk
    return text


def save_progress(output_dir: Path, batch_num: int, content: str):
    """Save individual batch result."""
    batch_file = output_dir / f"research-batch-{batch_num:02d}.md"
    batch_file.write_text(content, encoding="utf-8")
    print(f"  ✅ Saved: {batch_file.name}")
    return batch_file


def load_existing_batches(output_dir: Path) -> dict[int, str]:
    """Load any previously completed batch files (for resume support)."""
    existing = {}
    for f in output_dir.glob("research-batch-*.md"):
        try:
            num = int(f.stem.split("-")[-1])
            existing[num] = f.read_text(encoding="utf-8")
            print(f"  ♻️  Resuming: found existing {f.name}")
        except Exception:
            pass
    return existing

# ── Main ──────────────────────────────────────────────────────────────────────

def run_research(
    module_path: Path,
    module_name: str,
    output_dir: Path,
    root_context_path: Path,
    resume: bool = True,
    batch_size: int = BATCH_SIZE,
):
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("ERROR: Set ANTHROPIC_API_KEY environment variable")
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)

    # Setup
    output_dir.mkdir(parents=True, exist_ok=True)
    root_context = root_context_path.read_text(encoding="utf-8") if root_context_path.exists() else ""

    # Collect files
    print(f"\n🔍 Scanning: {module_path}")
    all_files = collect_files(module_path)
    batches = chunk_list(all_files, batch_size)
    total_batches = len(batches)
    total_files = len(all_files)

    print(f"📁 Found {total_files} files → {total_batches} batches of {batch_size}")

    if total_files == 0:
        print("ERROR: No files found. Check --module-path")
        sys.exit(1)

    # Print file list
    print("\nFiles to analyze:")
    for i, f in enumerate(all_files):
        rel = f.relative_to(module_path)
        print(f"  {i+1:3d}. {rel}")

    # Load existing batches if resuming
    existing_batches = load_existing_batches(output_dir) if resume else {}

    # ── Phase 1: Process each batch ──────────────────────────────────────────
    print(f"\n{'='*60}")
    print(f"PHASE 1: Processing {total_batches} batches")
    print(f"{'='*60}")

    batch_results = {}

    for batch_idx, batch_files in enumerate(batches):
        batch_num = batch_idx + 1

        if batch_num in existing_batches:
            print(f"\nBatch {batch_num}/{total_batches}: SKIPPED (already done)")
            batch_results[batch_num] = existing_batches[batch_num]
            continue

        print(f"\nBatch {batch_num}/{total_batches}: Processing {len(batch_files)} files...")
        for f in batch_files:
            print(f"  📄 {f.relative_to(module_path)}")

        # Build prompt
        file_contents = build_file_contents_block(batch_files, module_path)
        system = BATCH_SYSTEM_PROMPT.format(
            batch_num=batch_num,
            total_batches=total_batches,
            module_name=module_name,
        )
        user = BATCH_USER_PROMPT.format(
            file_count=len(batch_files),
            root_context=root_context[:3000],  # Keep root context lean
            file_contents=file_contents,
            batch_num=batch_num,
        )

        try:
            print(f"  🤖 Calling Claude ({MODEL})...")
            result = call_claude(client, system, user)
            batch_results[batch_num] = result
            save_progress(output_dir, batch_num, result)

            if batch_num < total_batches:
                print(f"  ⏳ Waiting {SLEEP_BETWEEN_BATCHES}s before next batch...")
                time.sleep(SLEEP_BETWEEN_BATCHES)

        except anthropic.RateLimitError:
            print(f"  ⚠️  Rate limited. Waiting 60s...")
            time.sleep(60)
            result = call_claude(client, system, user)
            batch_results[batch_num] = result
            save_progress(output_dir, batch_num, result)

        except Exception as e:
            print(f"  ❌ Batch {batch_num} failed: {e}")
            print(f"  💾 Partial results saved in {output_dir}/research-batch-*.md")
            print(f"  ▶️  Re-run with --resume to continue from batch {batch_num}")
            sys.exit(1)

    # ── Phase 2: Merge all batches ────────────────────────────────────────────
    print(f"\n{'='*60}")
    print(f"PHASE 2: Merging {total_batches} batch results...")
    print(f"{'='*60}")

    batch_docs = "\n\n---\n\n".join(
        f"## Batch {num} of {total_batches}\n{content}"
        for num, content in sorted(batch_results.items())
    )

    merge_system = MERGE_SYSTEM_PROMPT
    merge_user = MERGE_USER_PROMPT.format(
        batch_count=total_batches,
        module_name=module_name,
        total_files=total_files,
        date=datetime.now().strftime("%Y-%m-%d"),
        batch_docs=batch_docs,
    )

    print("  🤖 Merging with Claude...")
    merged = call_claude(client, merge_system, merge_user)

    # Save final research.md
    research_path = output_dir / "research.md"
    research_path.write_text(merged, encoding="utf-8")

    # Save manifest
    manifest = {
        "module_name": module_name,
        "module_path": str(module_path),
        "total_files": total_files,
        "total_batches": total_batches,
        "files_analyzed": [str(f.relative_to(module_path)) for f in all_files],
        "completed_at": datetime.now().isoformat(),
    }
    (output_dir / "research-manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )

    print(f"\n{'='*60}")
    print(f"✅ Research complete!")
    print(f"{'='*60}")
    print(f"\n📄 Final research doc: {research_path}")
    print(f"📋 Manifest:           {output_dir}/research-manifest.json")
    print(f"🗂️  Batch docs:         {output_dir}/research-batch-*.md")
    print(f"\nNEXT STEPS:")
    print(f"  1. Review {research_path}")
    print(f"     Pay special attention to Section 6 (⛔ STOP Signs)")
    print(f"  2. Make decisions on all STOP signs")
    print(f"  3. Run the Planning Agent (Phase 2)")
    print(f"     Prompt: migration-runs/{module_name}/02-PASTE-planning-agent.md")


# ── CLI ───────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Automated batched Spring → Quarkus research agent",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""
        Examples:
          # Basic usage
          python3 research_agent.py \\
            --module-path ./springboot3/src/main/java/org/acme \\
            --module-name benchmark \\
            --output-dir ./migration-runs/benchmark

          # With root context (recommended)
          python3 research_agent.py \\
            --module-path ./springboot3/src/main/java/org/acme \\
            --module-name benchmark \\
            --output-dir ./migration-runs/benchmark \\
            --root-context ./MIGRATION_ROOT_CONTEXT.md

          # Resume after a failure (skips completed batches)
          python3 research_agent.py \\
            --module-path ./springboot3/src/main/java/org/acme \\
            --module-name benchmark \\
            --output-dir ./migration-runs/benchmark \\
            --resume

          # Include test files
          python3 research_agent.py \\
            --module-path ./springboot3/src \\
            --module-name benchmark \\
            --output-dir ./migration-runs/benchmark \\
            --include-tests
        """)
    )
    parser.add_argument("--module-path", required=True,
                        help="Path to Spring module source directory")
    parser.add_argument("--module-name", required=True,
                        help="Short name for this module (used in output filenames)")
    parser.add_argument("--output-dir", required=True,
                        help="Directory to write research.md and batch files")
    parser.add_argument("--root-context",
                        default="MIGRATION_ROOT_CONTEXT.md",
                        help="Path to MIGRATION_ROOT_CONTEXT.md (default: ./MIGRATION_ROOT_CONTEXT.md)")
    parser.add_argument("--batch-size", type=int, default=BATCH_SIZE,
                        help=f"Files per batch (default: {BATCH_SIZE})")
    parser.add_argument("--resume", action="store_true",
                        help="Skip batches that already have output files")
    parser.add_argument("--dry-run", action="store_true",
                        help="List files that would be analyzed without calling API")

    args = parser.parse_args()

    module_path = Path(args.module_path).resolve()
    output_dir = Path(args.output_dir).resolve()
    root_context_path = Path(args.root_context).resolve()

    if not module_path.exists():
        print(f"ERROR: Module path not found: {module_path}")
        sys.exit(1)

    if args.dry_run:
        files = collect_files(module_path)
        batches = chunk_list(files, args.batch_size)
        print(f"DRY RUN: {len(files)} files → {len(batches)} batches of {args.batch_size}")
        for i, batch in enumerate(batches):
            print(f"\nBatch {i+1}:")
            for f in batch:
                print(f"  {f.relative_to(module_path)}")
        return

    run_research(
        module_path=module_path,
        module_name=args.module_name,
        output_dir=output_dir,
        root_context_path=root_context_path,
        resume=args.resume,
        batch_size=args.batch_size,
    )


if __name__ == "__main__":
    main()
