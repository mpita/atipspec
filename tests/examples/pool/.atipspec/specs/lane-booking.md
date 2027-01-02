---
capability: lane-booking
---
# Lane booking

## Goal

A member has a lane without ringing anybody. It is [Book a lane](../../docs/what-we-want.md#book-a-lane) and [Cancel in time](../../docs/what-we-want.md#cancel-in-time).

## Out of scope

Lessons and prices.

## Where it fits

The web page asks and the booking service writes, as `docs/how-it-will-be-built.md` says.

## Risks

Two people touch the same hour at the same moment.

## Requirements

### REQ-001: Book a lane

- AC-001: when a member books an hour that is free, the system shall show it with their name
- AC-002: if two members book the same lane and hour, then the system shall give it to the first and tell the other
- AC-003: if the hour is in August, then the system shall not book it

### REQ-002: Cancel in time

- AC-004: when a member cancels 2 hours before or earlier, the system shall ask for 0.00
- AC-005: when a member cancels later than 2 hours before, the system shall ask for the whole price
