# AGENTS.md — EventPhotobooth

## 1. Project Overview

EventPhotobooth runs offline on one Windows kiosk. See [the workflow](docs/readme.md) and [Windows setup](docs/setup.md).

### Architecture

- `main.py` starts the application. `core/` owns configuration, controller state, licensing, templates, image composition and event storage.
- `hardware/` contains the camera process and printer queue. Keep blocking work off the Qt UI thread.
- `ui/` contains PySide6/QML screens. `theme/retro_theme/` supplies tokens, reusable controls and assets.
- `admin_web/` serves the local FastAPI dashboard and plain HTML, CSS and JavaScript. Route operations through the controller.
- `config/config.json` holds shared settings. Each event has separate originals, final images and session records under the configured output directory.

### Architecture Rules

- Preserve local authentication, CSRF checks and active-session and print-queue guards. Keep event operations scoped to the selected event.
- Preserve existing APIs, database schemas, communication protocols, and UI behavior.
- Do not move responsibilities between modules unless explicitly requested.
- Use existing code as the source of truth when documentation conflicts.
- Maintain backward compatibility unless otherwise requested.

## 2. Task Scope

- Implement only the explicitly requested changes.
- Do not add features, refactor, rename, or redesign unrelated code.
- Do not modify unrelated modules without a verified dependency.
- Do not introduce dependencies without necessity or approval.
- Ask questions only when essential requirements are missing.
- Do not perform speculative improvements.

## 3. CodeGraph-First Exploration

When `.codegraph/` exists, use CodeGraph before repository-wide searches or reading source files.

### Preferred Workflow

1. Identify the likely affected module from the request.
2. Use CodeGraph to locate relevant symbols, files, and dependencies.
3. Inspect only the necessary source sections.
4. Check callers, callees, and impact when changing shared behavior.
5. Expand exploration only when the initial results are insufficient.

### Preferred Tools

Use CodeGraph MCP tools when available:

- `codegraph_explore`: Discover relevant symbols, source, and call paths.
- `codegraph_node`: Inspect a specific symbol or file.
- Other available CodeGraph tools: Inspect callers, callees, and change impact as needed.

CLI fallback when MCP is unavailable:

```powershell
codegraph explore "camera capture"
codegraph query "capture"
codegraph callers "capture"
codegraph callees "capture"
codegraph impact "capture"
```

Use actual symbol names when known. Do not repeatedly run broad queries.

### Exploration Rules

- Prefer CodeGraph over `grep`, `rg`, `find`, or broad directory scans for code discovery.
- Use targeted text searches when searching literals, configuration values, assets, or information absent from the graph.
- Treat CodeGraph as a navigation index, not a replacement for source verification.
- Verify current source before editing when graph results are incomplete or stale.
- Do not assume dynamically resolved relationships are always accurate.
- Avoid reading entire files when relevant functions or line ranges are sufficient.
- Never repeatedly read unchanged content without a specific reason.
- If command output is truncated, narrow the query instead of repeating the same command.
- Reuse previously collected context within the task.
- Do not explore unrelated modules without a concrete dependency.

### Index Management

- If `.codegraph/` does not exist, do not initialize it without user approval.
- If the index is stale, use `codegraph sync` when necessary.
- Do not rebuild the entire index unless required.
- Do not modify or commit CodeGraph-generated database files.

## 4. Implementation

- Make the smallest safe change that satisfies the request.
- Follow existing architecture, naming conventions, and code style.
- Prefer modifying existing code over creating unnecessary files.
- Avoid rewriting entire files for small changes.
- Reuse existing functions, utilities, and patterns.
- Avoid unnecessary abstractions and complexity.
- Preserve existing workflows and public interfaces.
- Never delete or overwrite user data without explicit authorization.
- Do not modify unrelated files or perform unrelated cleanup.

## 5. Testing

- Run targeted tests in `tests/test_event.py` with the project virtual environment. Use temporary storage and mock devices for event switching, deletion and printing. Never exercise destructive tests on operator data.
- Run focused lint, type checks, or build checks when appropriate.
- Avoid full-project testing unless requested or justified by the change.
- Do not fix unrelated failures.
- Never claim tests passed unless executed.
- Report tests that could not run and the reason.

## 6. Performance & Token Efficiency

### Tool Usage

- Minimize unnecessary tool calls, file reads, and command output.
- Prefer one focused CodeGraph query over multiple broad searches.
- Avoid repeating searches or analysis already completed.
- Do not read entire directories or dump large files unnecessarily.
- Request specific source ranges instead of full-file output.
- Avoid repeated reads caused by truncated output.
- Do not generate large diagnostic logs unless required.
- Do not perform unrelated research.

### Context Management

- Keep exploration focused on the current task.
- Reuse known file paths, symbols, and dependencies.
- Read documentation only when needed.
- Avoid loading multiple large Markdown documents without a clear purpose.
- Keep tool output concise while retaining information needed for correctness.
- Do not sacrifice correctness or necessary verification to reduce token usage.

### Execution

- Execute directly when requirements are clear.
- Avoid lengthy plans for straightforward tasks.
- For complex tasks, use a brief internal plan and proceed.
- Avoid repetitive progress messages.
- Stop when the requested change is implemented and verified.

## 7. Documentation

- Write technical documentation, code comments, docstrings, and agent instructions in concise English.
- Preserve Vietnamese or other languages in customer-facing content where required.
- Avoid redundant explanations and duplicated documentation.
- Update documentation only when affected by the requested change.
- Do not rewrite existing documents solely to change their language unless requested.

## 8. Final Response

Keep the final response concise and use this format:

**Changed:**
- Modified files and key changes.

**Tested:**
- Pass / Fail / Not run, with relevant details.

**Issues:**
- Only unresolved issues or limitations.

Do not repeat the original request or provide lengthy summaries.

## Core Principle

**Do exactly what was requested. Use CodeGraph to locate relevant code, make the smallest safe change, verify what matters, and stop.**