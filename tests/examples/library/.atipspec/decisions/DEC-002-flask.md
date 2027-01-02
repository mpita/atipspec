---
id: DEC-002
title: "The web part is Flask"
status: accepted
affects: []
supersedes: null
date: 2026-02-12
---

# DEC-002: The web part is Flask

## Context

There are three addresses, and the person who looks after the program knows Flask.

## Decision

`backend/app.py` is Flask, and no other module knows that there is a web page.

## Alternatives

- Django: it brings its own database layer, and here every query is written by hand.

## Consequences

What is allowed is checked in `backend/readers/access.py`, as Flask checks nothing by itself.

## Revisit when

There are more than thirty addresses.
