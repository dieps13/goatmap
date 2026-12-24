# Standard: Decision Prompts

## When to Use

Apply whenever asking the human user to choose between options during Gate 1 alignment, blocked execution, design discussions, or Gate 2 review.

## Standard

- Never present bare labels such as "Option A / Option B" without plain-language trade-offs.
- For each choice, state:
  1. **Context:** One sentence describing what is decided and why it is needed now.
  2. **Behavior:** Plain-language summary of what each option does.
  3. **Trade-offs:** Concrete gains, costs, and risks of each option.
  4. **Impact and reversibility:** Files, workflow, or user impact, and whether changing later is cheap or costly.
  5. **Recommendation:** Which option is preferred, why, and when another option wins.
- Use clear, direct prose (no cryptic fragments) whenever asking the user to decide.
- Record durable architectural decisions as a new dated ADR under `vibe/docs/adrs/`.

## Verification

- Confirm every decision prompt lets the user decide in one read without inspecting source files or decoding labels.
