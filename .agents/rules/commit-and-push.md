---
alwaysApply: true
---

Commit and push eagerly on dev branches. Commit history does not matter very much, and pushing then running validation is better than waiting for validation to finish before pushing because pushing early gives you a head start on CI and you can always re-push if validation uncovers a bug that you need to fix. Similarly, when working on a change that will result in a PR, create the PR early and push to it early and often.
