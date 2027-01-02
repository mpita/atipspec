---
capability: loans
---
# Loans

## Goal

A reader takes a book home and everybody knows when it comes back.

## Out of scope

Books that travel from one town to another.

## Where it fits

`backend/loans/`. It uses the shelves and the cards, and changes no contract.

## Risks

A wrong day makes people pay for nothing.

## Requirements

### REQ-001: Lend a book (FR-1)

- AC-001: when a reader takes a book, the loan shall end 21 days later
  - Test: tests/test_rules.py::DueDate::test_it_lasts_21_days
  - Code: backend/loans/rules.py::due_date
- AC-002: if the book is at somebody's home, then the system shall not lend it
  - Test: tests/test_lending.py::Lending::test_a_book_that_is_out
  - Code: backend/loans/lending.py::lend

### REQ-002: Five books at most (FR-2)

- AC-003: if a reader has 5 books at home, then the system shall not lend them another one
  - Test: tests/test_rules.py::Limit::test_a_sixth_book
  - Code: backend/loans/rules.py

### REQ-003: A book that comes back damaged (FR-3)

- AC-004: when a book comes back damaged, the system shall ask the reader for what the book cost

### REQ-004: A book that comes back late (FR-11)

- AC-005: when a book comes back 3 days late in a town without its own price, the system shall ask for 60 cents
  - Test: tests/test_fines.py::Fines::test_each_day_late
  - Code: backend/loans/fines.py::fine
- AC-006: when a fine is more than the cost of the book, the system shall ask for that cost

### REQ-005: Never due on a day that is closed

As the towns asked in [Opening days](../../docs/requirements.md#opening-days).

- AC-007: if the last day of a loan is one that the library closes, then the loan shall end on the next one that it opens
  - Test: tests/test_rules.py::DueDate::test_it_is_never_a_day_that_the_library_closes
  - Code: backend/loans/rules.py::due_date, backend/loans/calendar.py::next_open_day
