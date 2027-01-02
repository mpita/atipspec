---
capability: door
---
# Door

## Goal

Who booked comes in without anybody at the desk. It is [The door opens by itself](../../docs/what-we-want.md#the-door-opens-by-itself).

## Out of scope

The doors of the changing rooms.

## Where it fits

A computer at the door, apart from the rest.

## Risks

A door that does not open leaves people in the street.

## Requirements

### REQ-001: It opens to who booked

- AC-001: when a member passes their card 10 minutes before their hour or later, the door shall open
- AC-002: if a card has no booking in that hour, then the door shall stay closed

### REQ-002: It opens without the line

- AC-003: while the booking service does not answer, the door shall open to who booked before midnight
