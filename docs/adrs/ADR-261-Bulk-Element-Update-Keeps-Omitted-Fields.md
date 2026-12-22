# ADR-261: Bulk Element Update Keeps the Fields the Caller Left Out

| Field | Value |
|-------|-------|
| **Decision ID** | ADR-261 |
| **Initiative** | A bulk element edit must not wipe fields it did not mention |
| **Proposed By** | Product owner (2026-12-23) |
| **Date** | 2026-12-23 |
| **Status** | Approved |

---

## ADR (WH(Y) Statement format)

**In the context of** `POST /api/batch/elements/update` (ADR-200), which the
MCP `update_elements` tool and the CLI `iris update elements` command pass
through unchanged, and the single `update_element` tool (ADR-178), which reads
the element and merges the caller's changes over it,

**facing** a bulk edit that sent `name`, `change_summary` and `data` for each
element, and no `description`. Every element's description was wiped. The
batch service built the new version from the item alone:
`item.get("description")`, `item.get("data") or {}` and
`item.get("metadata")`. A missing key became `None` or `{}` and was written as
the new version. The single tool keeps fields the caller leaves out, so the
same edit made one element at a time was safe,

**we decided to** make the batch endpoint merge each item over the element's
current version:

1. For `name`, `description`, `data` and `metadata`, a key missing from the
   item keeps the stored value. The router already dumps items with
   `exclude_unset`, so the service can tell a missing key from a `null`.
2. An explicit `null` still clears `description` and `metadata`, and `{}`
   still clears `data`, as on `PUT /api/elements/{id}`. An empty string
   clears `description`.
3. `name` is no longer required on an item. A `null` name fails that item
   only, with "name cannot be empty".
4. `package_id` keeps its tri-state rule: omit, `null` or a UUID.
5. The MCP tool description says that omitted fields are kept,

**and neglected** (a) merging in the MCP tool, as `update_element` does.
Rejected: it costs one GET per item, and the CLI and any script that calls the
endpoint would still wipe fields; (b) dropping `None` values in the service.
Rejected: callers could no longer clear a description or metadata in bulk;
(c) keeping `name` required. Rejected: an edit to only a description or only
`data` would still have to resend every name, which is the round trip the
bulk tool exists to save,

**to achieve** bulk element edits that change only what each item names, the
same as single edits,

**accepting that** a caller that relied on leaving `description` or
`metadata` out to clear them must now send `null`. The service reads the
current version once per item that leaves a field out.

---

## Consequences

- No schema change, no migration. Protocol §15 is not engaged.
- No new endpoint, tool or command, so surface parity (protocol §14) is
  unchanged.
- `change_summary` belongs to the new version only. Leaving it out still
  writes no summary.
- `BatchElementUpdateItem` still ignores `detail_diagram_id` and
  `parent_element_id`. Bulk updates never touch them.

## Dependencies

- ADR-178 (update tools), ADR-184 (`package_id` tri-state), ADR-200 (batch
  element create and update), ADR-259 (set update keeps omitted fields).

## References

- Implementation spec: [SPEC-261-A](./specs/SPEC-261-A-Bulk-Element-Update-Keeps-Omitted-Fields.md)
