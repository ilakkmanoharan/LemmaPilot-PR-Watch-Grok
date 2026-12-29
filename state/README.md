# State

Optional public-safe ledger snapshots may be written here (`ledger.json`).

Workflows prefer uploading **artifacts** instead of committing ledger churn on every run. Use `discover --force-ledger-write` only when intentionally persisting a public-safe snapshot.

Never store personal emails, private repository names, tokens, lease secrets or private research in this directory.
