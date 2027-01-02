# How it is built

## The day of the boxes

The boxes go out on Thursday. When Thursday is a holiday they go out the day after. That day is worked out in `packages/dates/src/week.ts` and nowhere else.

## Distances

The distance between two villages is in a table of our own, `packages/routes/src/distance/table.ts`. There are nineteen villages and they do not move, so nobody pays for a service of maps.

## Between the shop and the drivers

The drivers see what people ordered through `apps/shop/openapi.json`. Neither of the two imports the other.

## What people send

What arrives at the shop is checked with zod, because a wrong quantity once left forty boxes at one door.
