# New Chat Reminder — AI Coding Session

Use this checklist when starting a new chat in GitHub Copilot or OpenAI Codex.

## Before sending the task
- [ ] Open the correct project/repository folder in VS Code.
- [ ] Check that `AGENTS.md` exists at the project root.
- [ ] For GitHub Copilot, check `.github/copilot-instructions.md` exists.
- [ ] Locate the relevant approved specification(s) before requesting implementation.
- [ ] If continuing old work, review `PROJECT_STATUS.md` (if used) and provide only relevant current status.
- [ ] State the task, expected result, and constraints.

## Copy-and-use starter prompt

Please follow this repository's `AGENTS.md` and any instructions supported by the current coding agent.

Task:
[Describe the task and expected result here.]

First inspect only the relevant files and report:
1. Current state / likely root cause
2. Relevant existing specifications and whether they cover this task
3. Proposed specification changes (if needed), including acceptance criteria and test scenarios
4. Proposed specification files to create/update
5. Risks, unresolved questions, and non-goals

Do not edit any files until I explicitly approve the proposal. After approval, update only the agreed specification and wait for my explicit approval of the updated specification before planning or implementing code. Keep scope narrow, minimize unnecessary context/AI credit usage, and report actual test results.

## During the session
- [ ] Review and approve the proposed spec scope.
- [ ] Review the updated specification before approving implementation.
- [ ] Approve only the intended implementation scope; clarify anything unclear.
- [ ] If requirements or scope change materially, return to the specification review phase.
- [ ] At the end, ask for a concise summary of changed specs/code/tests, actual results, risks, and remaining work.

## Important
Repository instruction files guide the agent but do not guarantee that every tool/version loads or obeys them in every mode. For a new chat, verify that the agent follows the workflow. A reminder prompt is useful for important tasks.
