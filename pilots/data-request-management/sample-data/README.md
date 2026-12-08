# Sample data

All sample data used by the pilot is synthetic. `../requirements/routing-rules.csv`
is the synthetic routing configuration supplied to the co-worker; the generated
application seeds equivalent rules (see the generated `app/seed.py`). The
`customer-service` category intentionally has no routing rule so that the
"unmatched requests enter an administrator queue" criterion (US-003) can be
demonstrated.
