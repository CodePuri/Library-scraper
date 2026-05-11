# Outdated / Deferred Code Index
This folder stores code and docs that were intentionally removed from the active scraper scope.
Default behavior for agents: ignore everything under `outdated/` unless a task explicitly asks for legacy prompt-enhancement or MCP functionality.

## Why this exists
The repository was refocused to a scraper-first project (`Library Scraper`).
Prompt-enhancement product code and MCP integrations were preserved for reference, but they are not required to run or evolve the scraper pipeline.

## Deferred groups
- `outdated/api/` (`context.py`, `enhance.py`, `mcp.py`, `refine.py`): legacy FastAPI endpoints for prompt enhancement workflows and MCP transport.
- `outdated/core/context_loader.py`, `outdated/core/mcp_tools.py`, `outdated/core/normalize.py`, `outdated/core/safety.py`: supporting modules for enhancement logic, MCP tool exposure, and prompt-level normalization/safety.
- `outdated/core/prompts/enhance_system.md`, `outdated/core/prompts/refine_system.md`: system prompts used by the removed enhancement/refinement APIs.
- `outdated/static/index.html`: prompt-enhancement web UI.
- `outdated/mcp_stdio.py`: stdio MCP shim and Claude config installer.
- `outdated/test_mcp_integrated.py`, `outdated/test_stdio_shim.py`: tests tied to MCP integration.
- `outdated/storage/store.py`, `outdated/storage/data/user_*.json`: user-context persistence used by enhancement memory flows, not by scraper refresh.
- `outdated/docs/superpowers/`, `outdated/.superpowers/`, `outdated/.claude/`: brainstorming artifacts and local agent config related to prior enhancement/MCP work.
- `outdated/AGENTS.md`, `outdated/CLAUDE.md`, `outdated/DESIGN_DIRECTION.md`, `outdated/THINKVELO_BUILD*.md`: prior product/build guidance for ThinkVelocity prompt-enhancement development.

## Active scope reminder
For scraper work, focus on:
- `core/prompt_library/`
- `api/library.py`
- `scripts/refresh_prompt_library.py`
- `docs/prompt-library-refresh.md`
- `main.py`
