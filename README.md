# LemmaPilot PR-Watch Grok — staged public reference observer

This branch is not a deployed worker. The canonical hourly LemmaPilot watch is the sole official proof-delivery writer. No scheduled or push-triggered watcher, issue/email sender, owner merge sweep, fork refresh, or prepared-submission delivery is enabled by this branch. Environment flags cannot override the hard interlock. No paid Actions are authorized.

The public observer reads only allowlisted repositories whose public visibility is established. Its exports use a typed allowlist; private and unknown records, free text, source paths, head refs, labels, derived proof identifiers, and unsanitized exceptions are excluded. Parent/child and prepared-intent reconciliation stays with the private canonical worker. Enumeration helpers are diagnostic, not delivery receipts.

An exact GitHub receipt requires the official destination, author, actual PR state, exact changed target, immutable head repository/SHA and byte-identical submitted source digest. An occupied target, a problem page, queued state or matching filename is not proof of this receipt. The public reference cannot establish official checker eligibility or branch-protection/security/review clearance; it never submits or merges.

See [SETUP](docs/SETUP.md) for offline review. Earlier design documents describe proposals, not enabled runtime.
