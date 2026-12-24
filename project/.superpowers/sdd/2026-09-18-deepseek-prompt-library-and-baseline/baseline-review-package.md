# Baseline task review package

The checkout has no Git metadata, so a SHA diff is unavailable. Review the exact current changes below against the brief and report.

## Changed test

`test_workbench_web.py:73-76`

```python
page=client.get(f"/projects/{pid}")
assert page.status_code==200
html=page.get_data(as_text=True)
assert all(label in html for label in ("视觉细化台","素材库","缺图生图 Prompt","即梦任务包"))
```

## Changed template expression

`templates/workbench.html:42`

```jinja2
{% if s.elaboration %}
<script type="application/json" data-elaboration-base>{{s.elaboration|tojson}}</script>
<div class="elaboration-items">
{% for item in s.elaboration['items'] %}
```

The remaining `.items()` occurrences are `project.rule_audit.items()` and `providers.items()` and intentionally iterate dictionary key/value pairs.

## Test evidence

`python -m pytest -q test_workbench_web.py test_theatrical_ui.py`

Result: `1 passed in 0.66s`.
