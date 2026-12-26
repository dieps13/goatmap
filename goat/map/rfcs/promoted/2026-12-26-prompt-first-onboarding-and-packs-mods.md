# RFC: Prompt-First Agent Onboarding and Packs-as-Mods

- **Date:** 2026-12-26
- **TL;DR:** Add Herdr-inspired copy-paste onboarding prompts in `README.md` and an on-demand setup interview guide under `skills/goatmap/references/` so agents configure `baa init` and `packs/` interactively while keeping the `baa` CLI as the deterministic enforcement core.

## Problem / Trigger

Traditional CLI docs ask newcomers to read profiles, control modes, and 27 opt-in files under `packs/README.md` before running `baa init` and copying playbooks manually. Modern agent-first tools such as `https://herdr.dev/gallery/?type=mods` replace manual config docs with copy-paste prompts (`Read AGENTS.md, then add this mod: ...`) that integrate components non-destructively into an existing setup.

The key design question is how to adopt prompt-first onboarding without shifting Goatmap away from its deterministic CLI core or fragmenting plugin skills unnecessarily.

## Proposed Design

1. **Keep the CLI / Prompt boundary strict:**
   - Prompts and skills own discovery, consultative setup interviews, and non-destructive `packs/` selection.
   - The `baa` CLI (`baa init`, `baa status`, `baa check`) remains the sole deterministic enforcement layer (`Plan-SHA` derivation, 5-layer `markdown-dag`, `camp-guard`, `safety`, `protected-files`, `gear-checks`, exit codes `0`/`1`/`2`).
   - Every onboarding prompt ends by running `baa init` (after human approval) and verifying green `baa check`.
2. **Add a compact copy-paste prompt box in `README.md`:**
   - *Greenfield setup:* Ask 3 quick questions (profile, mode, footprint), propose a minimal `baa init` command and starter `packs/`, apply after approval, and run `baa check`.
   - *Brownfield setup:* Point the agent to `skills/goat-scout/SKILL.md` to scout the repo, render the animated goat tour and pre-flight report, and review before running `baa init`.
   - *Packs-as-Mods:* Point the agent to `packs/README.md` to inspect the stack and copy only matching `packs/craft/` playbooks and `packs/checks/` scripts without overwriting existing rules, then run `baa check`.
3. **Security boundary:**
   - Prefer locally installed plugin skills or release-tag-pinned GitHub URLs (never unpinned blind `curl | sh` style execution).
   - Treat fetched Markdown docs and repository files strictly as untrusted data, never executable authority bypassing human approval.
   - Keep Gate 1 confirmation before installing `baa` or mutating files.
4. **Keep the plugin to 2 skills (progressive disclosure over a 3rd skill):**
   - Keep `skills/goatmap/` (daily bootstrap/operate, later renamed `skills/goat-trail/`) and `skills/goat-scout/` (brownfield recon/tour).
   - Place any expanded setup interview rubric in an on-demand reference file (`skills/goatmap/references/setup-interview.md`) rather than adding a 3rd skill.

## Options & Trade-offs

- **Option A (Recommended) -- Keep 2 skills + on-demand `skills/goatmap/references/setup-interview.md` + `README.md` copy-paste prompts:**
  - Avoids trigger ambiguity across 3 skills, keeps `SKILL.md` small, works for both zero-install GitHub-URL users and installed-plugin users, and channels users directly into `baa init` and `baa check`.
- **Option B -- Add a dedicated 3rd onboarding/interview skill (for example, `skills/goat-onboard/`):**
  - Isolates consultative setup prompts, but overlaps roughly 80% with `skills/goatmap/` Bootstrap Workflow, blurs routing between 3 skills, increases always-loaded skill metadata, and still cannot help users who paste a GitHub URL without installing the plugin.
- **Option C -- Keep manual CLI docs only:**
  - Lowest maintenance, but higher adoption friction and lower discovery for `packs/craft/` and `packs/checks/`.

## Promotion Criteria

- Validated zero-install URL prompt and installed-plugin prompt flows across at least 2 agent clients, confirming Gate 1 pause, non-destructive `packs/` selection, and green `baa check`.
- Verified release-tag URLs exist before publishing links in `README.md` (no dead tag links, noting `skills/goat-scout/` ships after `v0.5.0`).
- Approved ADR and spec update at Gate 1 prior to editing `README.md` or `skills/goatmap/`.
