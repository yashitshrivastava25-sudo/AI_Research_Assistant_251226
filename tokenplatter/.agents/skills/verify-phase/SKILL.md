---
name: verify-phase
description: Use when a build phase is finished, to check it before reporting done.
---

1. Run backend lint, type check and pytest.
2. Run the Angular build and unit tests.
3. Start the app and exercise the phase's user flows in the browser, including one error case.
4. Search the changed code for TODOs, hardcoded demo values, dead buttons and exposed secrets.
5. Report passed, failed and not tested, each with evidence.
