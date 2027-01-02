---
id: DEC-003
title: "The bookings are in PostgreSQL"
status: accepted
affects: [lane-booking]
supersedes: null
date: 2026-10-19
---

# DEC-003: The bookings are in PostgreSQL

## Context

Two members can touch the same hour at the same moment.

## Decision

The booking service keeps the bookings in PostgreSQL, with one row for each lane and hour that no other can repeat.

## Alternatives

- A sheet that the desk shares: it does not say who was first.

## Consequences

Somebody has to make a copy each night.

## Revisit when

There is more than one pool.
