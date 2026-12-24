# Baseline rendering fix report

## Files changed

- `templates/workbench.html`
  - Changed the visual-elaboration item loop from `s.elaboration.get('items', [])` to explicit key access: `s.elaboration['items']`.
- `test_workbench_web.py`
  - The elaboration/asset web-flow test now asserts `GET /projects/{pid}` returns HTTP 200 before inspecting UI labels.

No prompt-library files, README files, or unrelated code were changed.

## Root cause

Jinja resolves dictionary attribute access before treating the name as a dictionary key. Therefore `s.elaboration.items` resolves to the dictionary `items()` method, not the elaboration item list, and iterating it raises `TypeError: 'builtin_function_or_method' object is not iterable`, producing a project-page rendering failure. Explicit bracket access addresses the actual `items` key.

The template search found two other `.items` calls: `project.rule_audit.items()` and `providers.items()`. Both are intentional dictionary-method calls (they unpack key/value pairs), so they were left unchanged.

## Reproduction evidence

Before the fix, the existing template used a `.get('items', [])` workaround, so the focused web test was already green in this checkout. The collision itself reproduces directly with Jinja:

```text
TypeError: 'builtin_function_or_method' object is not iterable
```

when rendering `{% for x in value.items %}` with `value={'items': [...]}`.

## Tests

Command:

```text
python -m pytest -q test_workbench_web.py test_theatrical_ui.py
```

Output:

```text
.                                                                        [100%]
1 passed in 0.66s
```

Pytest collected one test from the two requested files in this checkout; it passed with the HTTP 200 assertion and explicit-key template access.

## Self-review

The diff is limited to the requested template loop, the requested web-flow status assertion, and this report. The relevant page now uses explicit key access for the collision-prone dictionary key, while intentional `.items()` method calls remain unchanged.
