# Group 3: Docs and version — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task.

**Goal:** The runbook, the sample configuration and the version describe the idle bound and the new H3 age.

**Spec:** both delta specs under `openspec/changes/db-idle-transaction-timeout/specs/` and `design.md`.

## Global Constraints

- English source plus the Spanish `.po` catalog; `docs/check_translations.py` must pass.
- The kill-switch suffix in the docs is character for character `KILL_SWITCH` of `cmstestsuite/unit_tests/db/connect_options_test.py`.
- Services with the bound: `cmsContestWebServer`, `cmsAdminWebServer`, `cmsEvaluationService`, `cmsScoringService`, `cmsProxyService`, `cmsWorker`, `cmsTelegramBot`. Value 120 s, `SHOW` prints `2min`.
- The fork is public: no host names, sizes or other facts about the real server.
- Plain language, as in the rest of the runbook. Conventional Commits, `(#39)`.

## Review Focus

- The connection-check command of the runbook runs `python3 -c`, not a service: it will NOT show the idle bound, so the text must not promise `2min` there. Say how to see it on a service connection, or say what the command shows.
- A server whose URL already carries the old suffix keeps only the lock bound off: the runbook must say to use the new suffix.

---

### Task 3.1: Runbook, catalog and sample configuration

**Files:**
- Modify: `docs/contest-day.md`: the H3 row (more than 15 seconds), "When the database misbehaves" (what an idle-in-transaction error is, who has the bound, that the command line tools and the AWS export do not), "Switching the timeouts off" (new suffix, which now turns off both bounds, and the connection check text)
- Modify: the Spanish catalog of that page under `docs/locale/`
- Modify: the `[database]` comment of `config/cms.sample.toml`

- [ ] **Step 1:** Read the whole sections and `cms/db/connect_options.py` before editing. If the connection check needs to show the idle bound, do not invent a command that you have not run; report back.
- [ ] **Step 2:** Edit the English text, then update the catalog following how the previous change did it (`git log -p -1 -- docs/contest-day.md docs/locale`).
- [ ] **Step 3: Verify** `python3 docs/check_translations.py` (see the docs CI workflow for how it is run) passes, and that the suffix in the docs equals `KILL_SWITCH`.
- [ ] **Step 4:** Tick task 3.1 in `tasks.md`. **Commit** `docs: describe the idle transaction bound of the services (#39)`.

### Task 3.2: Version

**Files:** `pyproject.toml`

- [ ] **Step 1:** `version = "1.6.dev0+omi.20"`; search the repository for other places the previous version bump touched (`git log -p -1 --grep "omi.19"`).
- [ ] **Step 2:** Tick task 3.2. **Commit** `chore: bump the fork version to 1.6.dev0+omi.20`.
