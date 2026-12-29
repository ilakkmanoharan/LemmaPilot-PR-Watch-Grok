# Offline review of staged observer

Do not deploy, configure secrets, enable workflows, dispatch paid jobs, or activate a second writer. The existing hourly canonical worker retains all live submission and reviewer obligations.

With the declared Python dependencies available, run the full offline test suite and the focused safety regressions:

```sh
PYTHONPATH=src python -m unittest discover -s tests -p 'test_handoff_safety.py' -v
pytest -q
```

Passing tests are not live authorization. Fresh exact-head checks, security review, all unresolved review threads, actual branch protections, and explicit owner/budget authority remain required before any deployment. Prepared-child discovery is not a checker or proof receipt. Site receipts must be reconciled by the official private worker; this public package does not independently attest them.
