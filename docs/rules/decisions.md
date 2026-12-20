# Decision Prompt Rules

Source policy: [RULES.md](../../RULES.md) and [AGENTS.md](../../AGENTS.md).

## 1. When This Rule Applies

- Apply whenever asking the human user to choose between options in interactive Q&A, design discussions, or slice plans.
- Never present bare labels such as "Option A / Option B" without enough plain-language context to decide.

## 2. Required Context Per Option

1. **Decision context:** State in one plain sentence what is being decided and why a choice is needed now.
2. **Plain-language behavior:** Explain roughly what each option does in everyday terms, avoiding unexplained internal jargon.
3. **Trade-offs (pros and cons):** State what you gain and what you pay, lose, or risk with each option.
4. **Impact and reversibility:** Note what changes (files, workflow, or user experience) and whether switching later is cheap or costly.
5. **Recommendation and break-even condition:** Name the recommended option, explain why, and state when an alternative option is better.

## 3. Clarity & Formatting

- Write decision prompts in clear, direct prose or compact bullets; even when terse output mode is active, use full clarity when asking the user to decide.
- Match the user's language in conversation; keep repository docs and plans in English per [text-style.md](text-style.md).

## 4. Enforcement

- Enforced by human review during interactive sessions and plan reviews.
