---
id: DEC-001
title: "The week is kept in the browser"
status: accepted
affects: [shopping-list]
supersedes: null
date: 2026-04-20
---

# DEC-001: The week is kept in the browser

## Context

A list is opened in shops where the telephone has no connection.

## Decision

What a person chooses is kept in the browser, through `src/lib/storage.ts`, and is sent nowhere.

## Alternatives

- An account and a server: there would be passwords to look after for a shopping list.

## Consequences

With another telephone one starts again.

## Revisit when

Two people of a home want the same list.
