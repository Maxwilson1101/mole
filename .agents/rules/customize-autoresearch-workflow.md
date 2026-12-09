---
trigger: model_decision
description: Use when the user asks to design, customize, or troubleshoot an autoresearch workflow using Antigravity mechanisms or external tools.
---

# Customizing Autoresearch Workflows

When the user asks to customize an autoresearch workflow, you MUST follow these rules:

1. **Provide multiple workflow options.** You MUST combine domain-expert methods with Antigravity built-in mechanisms (background tasks, subagents, skills, and rules). Present distinct architectural options instead of a single fixed design.
2. **Do not assume tool proficiency.** You MUST NOT assume that the user knows `git`, `agy`, or `docker` commands. Explain every required command in plain, step-by-step instructions.
3. **Ground external tools in documentation.** When a workflow uses external tools, you MUST verify instructions against official documentation. Provide accurate, concrete commands and configuration details.
4. **Simulate the workflow draft.** After you create an initial workflow draft, you MUST run a realistic dry-run simulation. Identify practical failure points and edge cases before you finalize the workflow.
