# SPEC-261-A: Bulk Element Update Keeps the Fields the Caller Left Out

Implements **[ADR-261](../ADR-261-Bulk-Element-Update-Keeps-Omitted-Fields.md)**.

## 1. Changes

| File | Change |
|------|--------|
| `backend/app/batch/models.py` | `BatchElementUpdateItem.name` is optional (`None` default, `min_length=1` when given). Docstring states the field contract. |
| `backend/app/batch/service.py` | New `_merge_with_current_element`. For each item it takes `name`, `description`, `data` and `metadata` from the item when the key is present, else from `get_element`. An empty merged name fails the item. `batch_update_elements` passes the merged fields to `update_element`. |
| `mcp/src/iris_mcp/tools.py` | `update_elements` description: name is no longer marked required, and omitted fields are kept. |

The router is unchanged. It already dumps each item with
`model_dump(exclude_unset=True)`.

## 2. Field contract for each item of `POST /api/batch/elements/update`

| Field | Key missing | `null` | Value |
|-------|-------------|--------|-------|
| `element_id`, `expected_version` | 422 (required) | 422 | used |
| `name` | unchanged | item fails | set (empty string: 422) |
| `description` | unchanged | cleared | set (`""` clears) |
| `data` | unchanged | 422 | set (`{}` clears) |
| `metadata` | unchanged | cleared | set |
| `package_id` | unchanged | cleared | set |
| `change_summary` | none written | none written | written on the new version |

## 3. Tests (TDD)

- `backend/tests/test_batch/test_batch_create_update_elements.py::TestBatchUpdateKeepsOmittedFields`:
  the reported item (name, change_summary, data) keeps description and
  metadata; a description-only item keeps name, data and metadata; `null` and
  `{}` clear; `""` clears description; a `null` name fails the item only;
  `package_id` omit / `null` / UUID.
- `mcp/tests/test_update_tools.py::TestUpdateElements`: the tool forwards
  items without adding keys, and its description says omitted fields are
  kept.
- `cli/tests/test_integration_smoke.py::TestUpdateElementsEndToEnd`: MCP
  `update_elements` against a real backend keeps each element's description.

## 4. Acceptance criteria

- `update_elements` with items that leave out `description` never changes a
  description.
- `null` still clears `description`, `metadata` and `package_id` in bulk.
