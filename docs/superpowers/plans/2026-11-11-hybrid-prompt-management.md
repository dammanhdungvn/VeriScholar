# Hybrid Prompt Management Architecture Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Decouple all system and user prompts from business logic files into a dedicated Git-backed YAML Prompt Registry with Langfuse dynamic synchronization, in-memory TTL caching, and zero-downtime offline fallbacks.

**Architecture:** 
- A domain-structured directory `apps/api/src/api/prompts/**/*.yaml` stores prompt definitions, metadata, model hyperparameters, and template strings as the single source of truth in Git.
- A central `PromptManager` service (`apps/api/src/api/services/prompt_manager.py`) fetches the latest production prompt from Langfuse Prompt Registry when online, caches it in-memory with a 60-second TTL, and seamlessly falls back to local YAML templates when offline, in CI, or if Langfuse is unavailable.
- Services (`living_synthesis_service`, `technical_delta_service`, `wiki_service`, `socratic_agent`, `graph_extraction_service`) consume prompts exclusively through `prompt_manager.get_prompt(...)`.

**Tech Stack:** Python 3.12, PyYAML, Langfuse SDK 5.0.1, Pydantic v2, Pytest, FastAPI.

**Spec:** Brainstormed architecture specification agreed upon with user on 2026-11-11.

## Global Constraints
- Ground truth must always reside in Git-tracked YAML files in `apps/api/src/api/prompts/`.
- Zero network reliance in test environments: `settings.ENVIRONMENT == "test"` or unconfigured Langfuse keys must instantly use local YAML templates without any HTTP delays.
- Mustache syntax `{{ variable }}` must be used uniformly across all templates for 100% interoperability between local file rendering and Langfuse SDK `.compile()`.
- Backward compatibility: All existing test assertions (e.g. section titles, keywords, complexity strings) in existing unit and integration test suites must pass 100%.
- Code style: All code must conform to Ruff formatting and linting (100 char line limit, appropriate per-file ignores).

## Review Focus
1. **Offline and test environment resilience:** When Langfuse credentials are empty or network times out, `PromptManager` must never raise an unhandled exception and must transparently return the rendered local YAML template.
2. **Variable interpolation safety:** Missing optional variables must not crash the renderer; variables containing special characters or LaTeX backslashes (`\text{...}`) must be preserved without corruption.
3. **In-memory cache invalidation:** Cache entries must expire after TTL (default 60s) and allow manual flush for testing.
4. **Content fidelity:** Prompts extracted into YAML must retain the exact 100% academic Vietnamese depth, mathematical formulas (KaTeX), and guidelines established in previous refactors.
5. **Thread-safety & Performance:** Prompt retrieval and rendering must execute in sub-millisecond time (< 0.5ms) on cache hits.

---

### Task 1: Prompt Registry Architecture & YAML Schemas

**Files:**
- Create: `apps/api/src/api/prompts/__init__.py`
- Create: `apps/api/src/api/prompts/synthesis/cluster_dossier.yaml`
- Create: `apps/api/src/api/prompts/delta/technical_delta.yaml`
- Create: `apps/api/src/api/prompts/wiki/academic_explainer.yaml`
- Create: `apps/api/src/api/prompts/agents/socratic_agent.yaml`
- Create: `apps/api/src/api/prompts/extraction/graph_entities.yaml`
- Test: `apps/api/tests/unit/test_prompt_registry_schemas.py`

**Interfaces:**
- Produces: Validated YAML prompt files with metadata (`name`, `version`, `model_params`, `system_template`, `user_template`, `input_variables`).
- Consumes: PyYAML `yaml.safe_load`.

- [ ] **Step 1: Write the failing test for YAML prompt schema validation**

Create `apps/api/tests/unit/test_prompt_registry_schemas.py`:
```python
from pathlib import Path
import pytest
import yaml

PROMPTS_ROOT = Path(__file__).resolve().parents[2] / "src" / "api" / "prompts"

EXPECTED_PROMPTS = [
    "synthesis/cluster_dossier.yaml",
    "delta/technical_delta.yaml",
    "wiki/academic_explainer.yaml",
    "agents/socratic_agent.yaml",
    "extraction/graph_entities.yaml",
]

def test_prompt_files_exist_and_are_valid_yaml():
    for rel_path in EXPECTED_PROMPTS:
        file_path = PROMPTS_ROOT / rel_path
        assert file_path.is_file(), f"Missing expected prompt file: {rel_path}"
        with open(file_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        assert isinstance(data, dict), f"Prompt {rel_path} must be a YAML dictionary"
        assert "name" in data, f"Prompt {rel_path} missing 'name'"
        assert "version" in data, f"Prompt {rel_path} missing 'version'"
        assert "system_template" in data, f"Prompt {rel_path} missing 'system_template'"
        assert isinstance(data["system_template"], str) and len(data["system_template"]) > 20
        assert "input_variables" in data, f"Prompt {rel_path} missing 'input_variables'"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest apps/api/tests/unit/test_prompt_registry_schemas.py -v`
Expected: FAIL with "Missing expected prompt file".

- [ ] **Step 3: Create YAML prompt files with extracted Vietnamese academic templates**

1. Create `apps/api/src/api/prompts/__init__.py`.
2. Create `apps/api/src/api/prompts/synthesis/cluster_dossier.yaml`:
   - Name: `synthesis/cluster_dossier`
   - System template: Vietnamese Professor-level living synthesis prompt with 3 core sections (`1. Scientific Consensus & Active Debates`, `2. Evolutionary Trajectory & Milestones`, `3. Executive Paradigm Takeaways`), KaTeX formulas, no raw bracket wikilinks.
   - User template: `Topic: {{ topic_name }}\nCluster ID: {{ cluster_id }}\n\nAnalyzed Papers ({{ doc_count }} papers):\n{{ docs_text }}`
   - Input variables: `[topic_name, cluster_id, doc_count, docs_text]`
3. Create `apps/api/src/api/prompts/delta/technical_delta.yaml`:
   - Name: `delta/technical_delta`
   - System template: Vietnamese Technical Delta extractor for Inherited Foundation, Breakthrough Delta, Unsolved Vulnerability with complexity notation.
   - User template: `Paper Title: {{ title }}\nPublication Year: {{ year }}\n\nAbstract:\n{{ abstract }}\n\nFirst Chunk Content:\n{{ first_chunk }}`
   - Input variables: `[title, year, abstract, first_chunk]`
4. Create `apps/api/src/api/prompts/wiki/academic_explainer.yaml`:
   - Name: `wiki/academic_explainer`
   - Templates for 5-part academic explainer sections.
5. Create `apps/api/src/api/prompts/agents/socratic_agent.yaml`:
   - Name: `agents/socratic_agent`
   - Socratic researcher dialogue persona.
6. Create `apps/api/src/api/prompts/extraction/graph_entities.yaml`:
   - Name: `extraction/graph_entities`
   - Entity & relation extraction schema and rules.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest apps/api/tests/unit/test_prompt_registry_schemas.py -v`
Expected: PASS (all 5 prompt YAML files validated).

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/api/prompts apps/api/tests/unit/test_prompt_registry_schemas.py
git commit -m "feat(prompts): scaffold Git-backed YAML prompt registry"
```

---

### Task 2: Core PromptManager Service with Dynamic Langfuse Sync & Offline Fallback

**Files:**
- Create: `apps/api/src/api/services/prompt_manager.py`
- Test: `apps/api/tests/unit/test_prompt_manager.py`

**Interfaces:**
- Produces:
  ```python
  @dataclass
  class CompiledPrompt:
      name: str
      version: str
      system_prompt: str
      user_prompt: str | None
      model_params: dict[str, Any]
      source: Literal["langfuse", "local_yaml"]

  class PromptManager:
      def get_prompt(
          self,
          prompt_name: str,
          label: str = "production",
          variables: dict[str, Any] | None = None,
          fallback_to_local: bool = True,
      ) -> CompiledPrompt: ...
      def clear_cache(self) -> None: ...
  ```
- Consumes: `yaml.safe_load`, `Langfuse` client from `langfuse`, `api.core.config.settings`.

- [ ] **Step 1: Write the failing unit tests for PromptManager**

Create `apps/api/tests/unit/test_prompt_manager.py`:
- Test 1: `test_prompt_manager_loads_local_yaml_offline`: loads `synthesis/cluster_dossier` with local variables and returns `CompiledPrompt` with `source="local_yaml"`.
- Test 2: `test_prompt_manager_variable_interpolation`: verifies `{{ topic_name }}` is replaced with the supplied variable.
- Test 3: `test_prompt_manager_in_memory_cache`: consecutive calls within TTL return cached instance.
- Test 4: `test_prompt_manager_langfuse_graceful_fallback`: when Langfuse raises an error, it logs debug/warning and falls back to local YAML without raising an exception.
- Test 5: `test_prompt_manager_nonexistent_prompt_raises_keyerror`: requesting an unknown prompt name raises `FileNotFoundError` or `KeyError`.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest apps/api/tests/unit/test_prompt_manager.py -v`
Expected: FAIL with "cannot import name 'PromptManager'".

- [ ] **Step 3: Implement `PromptManager` in `apps/api/src/api/services/prompt_manager.py`**

- Support `CompiledPrompt` dataclass.
- Load YAML from `apps/api/src/api/prompts/{prompt_name}.yaml`.
- Implement regex variable compiler `re.sub(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}", ...)`.
- Implement cache dictionary with `time.monotonic()` expiration.
- Attempt Langfuse `get_prompt` when `settings.LANGFUSE_PUBLIC_KEY` is set and `settings.ENVIRONMENT != "test"`.
- Catch all Langfuse exceptions and fallback to local file.
- Provide singleton accessor `get_prompt_manager()`.

- [ ] **Step 4: Run unit tests to verify they pass**

Run: `uv run pytest apps/api/tests/unit/test_prompt_manager.py -v`
Expected: PASS (all 5 unit tests pass).

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/api/services/prompt_manager.py apps/api/tests/unit/test_prompt_manager.py
git commit -m "feat(prompts): implement PromptManager with Langfuse sync and local YAML fallback"
```

---

### Task 3: Refactor Living Synthesis & Technical Delta Services to use PromptManager

**Files:**
- Modify: `apps/api/src/api/services/living_synthesis_service.py`
- Modify: `apps/api/src/api/services/technical_delta_service.py`
- Test: `apps/api/tests/test_living_synthesis_explainer.py`
- Test: `apps/api/tests/unit/test_technical_delta_service.py`
- Test: `apps/api/tests/unit/test_living_synthesis_service.py`

**Interfaces:**
- Consumes: `get_prompt_manager().get_prompt(...)`.
- Produces: Identical JSON output and Markdown structure expected by API callers and existing tests.

- [ ] **Step 1: Update `living_synthesis_service.py` to use `PromptManager`**

In `apps/api/src/api/services/living_synthesis_service.py`:
- Replace inline `system_prompt` string declaration in `_synthesize_cluster_llm` with:
  ```python
  from api.services.prompt_manager import get_prompt_manager
  prompt = get_prompt_manager().get_prompt(
      "synthesis/cluster_dossier",
      variables={
          "topic_name": topic_name,
          "cluster_id": cluster_id,
          "doc_count": len(docs),
          "docs_text": docs_text,
      },
  )
  messages = [
      {"role": "system", "content": prompt.system_prompt},
      {"role": "user", "content": prompt.user_prompt or user_content},
  ]
  ```

- [ ] **Step 2: Update `technical_delta_service.py` to use `PromptManager`**

In `apps/api/src/api/services/technical_delta_service.py`:
- Replace inline `system_prompt` string declaration in `_extract_delta_llm` with:
  ```python
  from api.services.prompt_manager import get_prompt_manager
  prompt = get_prompt_manager().get_prompt(
      "delta/technical_delta",
      variables={
          "title": title,
          "year": year or "N/A",
          "abstract": abstract,
          "first_chunk": first_chunk,
      },
  )
  ```

- [ ] **Step 3: Run existing unit and regression tests**

Run: `uv run pytest apps/api/tests/test_living_synthesis_explainer.py apps/api/tests/unit/test_technical_delta_service.py apps/api/tests/unit/test_living_synthesis_service.py -v`
Expected: PASS (all 22 tests pass with 0 failures).

- [ ] **Step 4: Commit**

```bash
git add apps/api/src/api/services/living_synthesis_service.py apps/api/src/api/services/technical_delta_service.py
git commit -m "refactor(services): delegate synthesis and delta prompts to PromptManager"
```

---

### Task 4: Refactor Wiki Explainer Compiler & Graph Extraction Services

**Files:**
- Modify: `apps/api/src/api/services/wiki_service.py`
- Modify: `apps/api/src/api/services/graph_extraction_service.py`
- Modify: `apps/api/src/api/agents/socratic_agent.py`
- Test: `apps/api/tests/test_wiki_explainer_compiler.py`
- Test: `apps/api/tests/test_graph_extraction_service.py`

**Interfaces:**
- Consumes: `get_prompt_manager().get_prompt(...)`.

- [ ] **Step 1: Refactor `wiki_service.py` to load guidelines/templates from `wiki/academic_explainer.yaml`**

- Replace static strings with template definitions loaded from `PromptManager`.

- [ ] **Step 2: Refactor `graph_extraction_service.py` to load extraction prompt from `extraction/graph_entities.yaml`**

- In `extract_graph_from_document`, load `extraction/graph_entities` via `PromptManager`.

- [ ] **Step 3: Refactor `socratic_agent.py` to load system prompt from `agents/socratic_agent.yaml`**

- In `socratic_agent.py`, replace `SOCRATIC_SYSTEM_PROMPT` fallback with `prompt_manager.get_prompt("agents/socratic_agent")`.

- [ ] **Step 4: Run targeted test suites**

Run: `uv run pytest apps/api/tests/test_wiki_explainer_compiler.py apps/api/tests/test_graph_extraction_service.py -v`
Expected: PASS (all tests pass).

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/api/services/wiki_service.py apps/api/src/api/services/graph_extraction_service.py apps/api/src/api/agents/socratic_agent.py
git commit -m "refactor(prompts): decouple wiki, graph, and socratic prompts to PromptManager"
```

---

### Task 5: End-to-End Verification Across All 4 Verification Gates

**Files:**
- Modify: `pyproject.toml` (if needed for ruff ignore rules on prompts)
- Verify: Full codebase

- [ ] **Step 1: Gate 1 - Ruff Linter & Format Check**

Run: `uv run ruff check . && uv run ruff format --check .`
Expected: All checks passed! 0 errors.

- [ ] **Step 2: Gate 2 - Full Backend Pytest Suite**

Run: `uv run pytest`
Expected: 710+ passed, 100% exit code 0.

- [ ] **Step 3: Gate 3 - Full Frontend Vitest Suite**

Run: `npm --prefix apps/web run test`
Expected: 465 passed across 84 test suites.

- [ ] **Step 4: Gate 4 - Frontend Production Build**

Run: `npm --prefix apps/web run build`
Expected: `tsc -b && vite build` exits with code 0.

- [ ] **Step 5: Final Git Commit and Documentation**

Commit any remaining adjustments and record completion in plan.
