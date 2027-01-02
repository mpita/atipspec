# How it will be built

Three parts.

## The web page

Where members book and cancel. It keeps nothing: it asks the booking service for everything.

## The booking service

It knows who has each lane at each hour, and it is the only one that writes it.

## The door

A reader of cards with a small computer. Each night it takes the bookings of the next day, so that it opens also when the line is down.

## What holds for the three

| Rule | What |
| --- | --- |
| P-1 | An hour of a lane has one name or none |
| P-2 | The door never waits for the booking service |
| P-3 | Nobody sees who booked the lane beside theirs |
