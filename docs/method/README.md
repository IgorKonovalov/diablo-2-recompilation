# Method

The rules every document in this repository follows. They are public so that a reader can check a
tag, a pseudocode block or a table doc against the rule it claims to follow
([ADR-0039](../adrs/0039-harness-private-method-public.md)). Each file keeps its lane owner.

| File | What it rules | Owner |
|---|---|---|
| [evidence-rules.md](evidence-rules.md) | confidence tags, anchors, promotion, experiments, community cross-checks, the docs gate's mechanical checks | architect |
| [pseudocode-conventions.md](pseudocode-conventions.md) | the pseudocode and diagram conventions of `docs/specs/` | spec-writer |
| [spec-template.md](spec-template.md) | the shape of a spec | spec-writer |
| [table-doc-template.md](table-doc-template.md) | the shape of a table doc in `docs/tables/` | archivist |

The reverser's method (tooling, the runtime harness and its play rules, the finding template) is in
[`re/method/`](../../re/method/README.md). A change to `evidence-rules.md` takes a Tier A review
([ADR-0023](../adrs/0023-review-tiers-and-gate-first-fixes.md)).
