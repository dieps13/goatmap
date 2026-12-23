# TypeScript Adapter Recipe

Copy-paste `vibe.toml` configuration for TypeScript repositories using `tsc`, `eslint`, and `vitest`.

## `vibe.toml`

```toml
version = 1

[gates]
enabled = ["doc-check", "safety-scan", "floor-guard", "config-protection", "custom-checks"]
protected_configs = [
  "vibe.toml",
  ".githooks/*",
  "package.json",
  "package-lock.json",
  "tsconfig.json",
  "eslint.config.*",
  "vitest.config.*",
]
floor_patterns = [
  '\bdangerouslySetInnerHTML\b',
  '\beval\s*\(',
  '\bnew\s+Function\s*\(',
]

[commands]
fast = [
  { id = "tsc", cmd = ["npx", "--no-install", "tsc", "--noEmit"] },
  { id = "eslint", cmd = ["npx", "--no-install", "eslint", "."] },
]
full = [
  { id = "vitest", cmd = ["npx", "--no-install", "vitest", "run"] },
]
```

If you use `pnpm` or `yarn`, substitute `pnpm exec` or `yarn exec` (avoiding network downloads during verification). Replace `package-lock.json` with your repo's actual lockfile (`pnpm-lock.yaml` or `yarn.lock`).

Built-in `floor-guard` already blocks common JS/TS suppression comments and skipped-test calls; `floor_patterns` adds project-specific bans.

## Install Hygiene

Always disable lifecycle scripts during automated or CI installs:

```text
npm ci --ignore-scripts
pnpm install --frozen-lockfile --ignore-scripts
```

## LSP and MCP Notes

- Use the TypeScript language server (`typescript-language-server` or editor built-in TS server) backed by the workspace `tsconfig.json` (`strict: true`).
- Pair MCP servers (for docs lookup or browser checks) only where they speed verification; never weaken `[commands]` gates to compensate for missing MCP tools.
- Pass `--no-install` with `npx` so missing tools exit non-zero (`exit 2` or command error) instead of fetching packages at check time.
- For exit-0 JSON scanners such as `axe` or `semgrep`, use the fail-closed wrapper in [README.md](README.md#fail-closed-json-wrapper-for-exit-0-scanners).
