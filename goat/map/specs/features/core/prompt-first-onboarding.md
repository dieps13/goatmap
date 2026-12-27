# Feature Spec: Prompt-First Agent Onboarding and Packs-as-Mods

- **ADR:** [Prompt-First Onboarding and Packs-as-Mods](../../../adrs/2026-12-27-prompt-first-onboarding-and-packs-mods.md)
- **Standards:** [testing.md](../../../../craft/testing.md)

## Contract

1. **Two-skill plugin layout:**
   - The plugin MUST remain at two skills (`skills/goat-trail/` and `skills/goat-scout/`), with no third onboarding skill added.
   - `src/goatmap/` and `goat/config.toml` MUST remain unchanged.
2. **On-demand interview guide (`skills/goat-trail/references/setup-interview.md`):**
   - MUST exist, use pure ASCII and LF line endings, contain zero outbound Markdown links (`](`), and omit forbidden shell or hook bypass tokens.
   - MUST be linked one-hop from `skills/goat-trail/SKILL.md`.
   - MUST define read-only greenfield vs brownfield triage (routing brownfield repos to `skills/goat-scout/SKILL.md`), up to 3-4 clarifying questions, flag/pack recommendations, non-destructive `packs/` installation, and Gate 1 approval before installing `baa` or writing files.
3. **Copy-paste prompts (`README.md` and `packs/README.md`):**
   - `README.md` MUST stay pure ASCII and include copy-paste prompts for Greenfield setup, Brownfield scout-first setup (`skills/goat-scout/SKILL.md`), and selective Packs-as-Mods installation (`packs/README.md`), each ending with `baa check` and accompanied by a security/Gate-1 note.
   - `packs/README.md` MUST include a copy-paste prompt instructing agents to add matching playbooks/checks non-destructively and verify with `baa check`.
   - All `baa` invocations in `README.md` code blocks and inline code MUST pass `goat/gear/03_cli_docs_and_hooks.py`.

## Acceptance Criteria

- Pass (`0`): `skills/goat-trail/references/setup-interview.md` exists, is pure ASCII/LF with zero outbound links, and is linked from `skills/goat-trail/SKILL.md`.
- Pass (`0`): `README.md` and `packs/README.md` stay pure ASCII and pass `test_readme_and_packs_prompt_first_onboarding`.
- Quality gates: `ruff`, `pyright`, `tach`, `pytest`, `baa status`, and `baa check` (including `markdown-dag` and `gear-checks`) all exit `0`.
