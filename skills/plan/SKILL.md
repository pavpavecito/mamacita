---
name: plan
description: Scan the repo tree, generate a structured step-by-step plan, and route each step to the right model/API.
---

# /mamacita:plan

Turn a coding task into a step-by-step plan and route each step to its configured model role (`architect`, `coder`, `reviewer`, `fast`).

1. Call `plan_task(task="<user task>", repo_root=".", execute=False)` to generate the plan and model routing table.
2. Present the plan steps and assigned models clearly to the user.
3. If the user wants automated execution of the steps, re-run with `execute=True`.
