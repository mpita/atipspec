---
id: DEC-001
title: "One database for all the towns"
status: accepted
affects: [loans, catalogue]
supersedes: null
date: 2026-02-11
---

# DEC-001: One database for all the towns

## Context

Three towns start, and eleven more asked for it.

## Decision

All the towns share one database. Each table says the town of each row, and `backend/shared/tenant.py` says which one the work is for.

## Alternatives

- A database for each town: every change of the tables would be done fourteen times.
- A copy of the program for each town: nobody could look after fourteen of them.

## Consequences

A query that forgets the town shows one town what another one has.

## Revisit when

A town asks by law for its own database.
