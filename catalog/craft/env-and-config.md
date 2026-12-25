# Environment and Configuration Standard

## When to Use

Read when adding environment variables, config files, endpoints, paths, or runtime settings.

## Standard

- Never hardcode secrets, tokens, hostnames, ports, or machine-specific paths (`C:\Users\...`, `/Users/...`).
- Declare every required environment variable with an empty or placeholder value in `.env.example`, and keep real `.env` files gitignored.
- Validate required configuration at startup and fail fast with a clear error message instead of silently falling back to localhost or dev defaults.
- Resolve repository file paths relative to the project root rather than the caller's current working directory.
- Document default values, accepted types, and override precedence in one canonical config file.

## Verification

Run `gmap check --only safety` (or enable `no_local_paths.py`) and test startup behavior with a missing required variable to confirm a clean failure.
