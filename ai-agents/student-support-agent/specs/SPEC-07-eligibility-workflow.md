# SPEC-07: Exam eligibility workflow

| | |
|---|---|
| Type | Feature |
| Level | Medium |
| Area | Workflows and multi-step tools |
| Tests | `tests/test_spec_07_eligibility.py` |
| Start in | `workflows/eligibility.py`, rules in `data/documents/` |

## Problem

*"Can I write my exams?"* is the most common question in exam season. The
answer depends on three rules in two documents and on three kinds of student
record. Leaving this to the model gives different answers to the same
question. It must be a fixed, testable workflow that the model calls as a tool.

## Required behaviour

`check_exam_eligibility(ctx, student_id)` returns:

```json
{
  "student_id": "BIT2023CS045",
  "as_of": "2026-12-07",
  "overall": "eligible | conditional | not_eligible",
  "checks": [
    {"rule": "attendance | fees | lab_record", "course_code": "CS3502 or null",
     "status": "pass | condonation_required | action_required | fail",
     "detail": "human-readable reason", "citation": "<section id from CITATIONS>"}
  ],
  "actions": [{"description": "...", "deadline": "YYYY-MM-DD or null", "course_code": "... or null"}]
}
```

**Rules** (use the constants at the top of the module, and `ctx.today` for dates)

1. **Attendance**, one check per course, in course-code order:
   ≥ 75% `pass` (cite `attendance`); 65–74% `condonation_required` (cite
   `condonation`, add an action with no deadline); < 65% `fail` (cite `condonation`).
2. **Fees**, one check with `course_code: null`: outstanding > 0 is `fail` and
   the detail includes the amount; otherwise `pass`. Cite `fees`.
3. **Lab records**, one check per lab record, in course-code order. A record is
   complete only if submitted **and** every experiment is signed.
   - Complete: `pass` (cite `lab_deadline`).
   - Incomplete, and today is on or before the deadline (practical exam date
     minus 7 days): `action_required` with that deadline in the action (cite
     `lab_deadline`). The detail says what is missing, for example "2
     experiment(s) unsigned".
   - Incomplete and past the deadline: `fail` (cite `lab_late`).
   - No practical exam scheduled: `action_required` with deadline `null`.
4. Checks are ordered attendance, then fees, then lab records.
5. `overall`: any `fail` gives `not_eligible`; otherwise any
   `condonation_required` or `action_required` gives `conditional`; otherwise `eligible`.
6. `actions` are sorted by deadline, earliest first, with `null` deadlines last.
7. The same records and date always produce the same output.

## Acceptance criteria

- All tests in `test_spec_07_eligibility.py` pass.
- In chat, *"Am I eligible for my exams?"* as BIT2023CS045 explains the lab
  record deadline and condonation, citing the policy.
