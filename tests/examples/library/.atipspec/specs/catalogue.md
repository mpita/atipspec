---
capability: catalogue
---
# Catalogue

## Goal

People find a book of their library by a word. It is FR-6 of `docs/requirements.md`.

## Out of scope

Spelling mistakes.

## Where it fits

`backend/catalogue/`. The contract is `docs/api.json`.

## Risks

None.

## Requirements

### REQ-001: Find a book

- AC-001: when the word is of a title or of an author, a search shall give those books, whatever the case of the word
  - Test: tests/test_search.py::Search::test_title_or_author
  - Code: backend/catalogue/search.py::find_books
- AC-002: when there is no word, a search shall give 0 books
  - Test: tests/test_search.py::Search::test_no_word
  - Code: backend/catalogue/search.py::find_books
