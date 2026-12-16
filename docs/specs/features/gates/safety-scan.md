# SPEC: safety-scan Gate

- **Status:** Accepted
- **Release:** [v0.1](../../releases/v0-1.md)

## Scope

### In Scope
- Detection of unignored sensitive files (bare dotfiles and key files).
- High-signal secret pattern scanning and hidden/bidi Unicode detection across tracked and non-ignored untracked text files.

### Out of Scope
- Scanning ignored build artifacts, `.venv/`, `.git/`, or historical git commits (`git log -p`).
- Probabilistic high-entropy randomness heuristics prone to noisy false positives.

## Contract

Follows [CLI Contract](../core/cli-contract.md) and runs in `--stage fast` and `--stage full`:
- **Scan target:** MUST scan git-tracked files plus non-ignored untracked text files (explicitly checking bare dotfiles because `Path(".env").suffix == ""` per [Runtime Safety](../core/runtime-safety.md)), skipping binary files cleanly.
- **Sensitive filenames:** MUST flag `.env`, `.env.*` (except `.env.example`), `*.pem`, and `*.key` whenever not excluded by `.gitignore`.
- **Secret patterns:** MUST detect high-signal credentials including AWS access keys, GitHub PATs, PEM private key headers, JWT tokens, and generic high-signal API token prefixes.
- **Hidden Unicode:** MUST flag invisible/bidirectional control characters (`U+200B..U+200D`, `U+202A..U+202E`, `U+2066..U+2069`) anywhere in a file, and `U+FEFF` anywhere after byte offset `0` (leading UTF-8 BOM MAY pass unless malformed).

## Invariants & Failure Modes

- **Redaction invariant:** Both human text output and `--json` findings MUST report `(rule, file:line)` only and MUST NEVER echo secret values, matched tokens, or surrounding raw lines.
- Git file-enumeration errors (`git ls-files` non-zero) MUST return exit `2`.

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | Clean code + `.env.example` placeholder file | `0` | Passes with zero findings |
| Bad | Untracked unignored `.env` or `server.key` | `1` | Flags sensitive file path without reading secret body |
| Bad | AWS key, GitHub PAT, private key header, JWT, or mid-file `U+202E` | `1` | Emits `[FAIL] safety-scan <file>:<line>` with zero secret characters echoed |
| Error | Invoked outside a git repository / git unavailable | `2` | Fails closed with git error |

## Acceptance Criteria

- [ ] Tests prove exit `1` for `.env`, each secret class, and hidden bidi Unicode, asserting zero characters of the synthetic secret appear in stdout or JSON output.
- [ ] Tests verify `.env.example` and binary files do not cause false positives (`0`).
