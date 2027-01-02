# How it is built

One program for all the towns. Each part of it is a folder of `backend/`, and the rules below hold for all of them.

## Parts

`backend/shared` is what every other part stands on: which town the work is for, the database and money.

## Rules

### AD-1: Every query says its town

A table has the books of all the towns, so a query without the town shows one town what another one has.

### AD-2: Money is whole cents

Nothing adds or compares euros with decimals. They are written only when somebody reads them.

### AD-3: A rule of lending is a function without the database

So that it is tried with a day and a number, and nothing else.

## Who may use whom

- AD-10: `backend/shared` imports none of the other parts.
- AD-11: only `backend/loans` writes what is at the home of a reader.
- AD-12: a program of `tools/` uses the parts, and no part uses it.

## Numbers that the towns agreed

| Rule | What | How much |
| --- | --- | --- |
| AD-20 | Days that a loan lasts | 21 |
| AD-21 | Cents for each day late, where the town says nothing else | 20 |
| AD-22 | Books that a reader can have at home | 5 |

## Reports

### AD-2: A report names nobody

The town hall gets numbers, and never who read what.
