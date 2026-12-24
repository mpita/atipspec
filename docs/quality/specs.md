# Living specifications

One page per capability, kept next to the code and changed with it.

## One capability, one page

A change to a feature edits its page in the same task. Git keeps the old versions; the assistant reads only the current one.

## When it falls behind

If a criterion loses its test or its code, the final summary says so and the assistant proposes to update or retire the page:

```text
Specs       search.md: AC-002 lost tests/test_search.py::Search::test_empty: update it or retire it (status: retired)
```

If the named code changed and the page did not, it only asks to check it. Both are warnings, and they detect broken links, not meaning.

## Retire

A page with `status: retired` is no longer given to the assistant. Nothing deletes one without asking you. To list pages whose links all lead nowhere:

```bash
atipspec workspace status
```

## Pages that already existed

A page that was in Git before, or that arrived with a teammate's commits, asks nothing until it is changed here, and then only about that change.
