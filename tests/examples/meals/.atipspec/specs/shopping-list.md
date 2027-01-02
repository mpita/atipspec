---
capability: shopping-list
---
# Shopping list

## Goal

One list with what the dinners of the week need.

## Out of scope

Prices, and which shop has each thing.

## Where it fits

`src/pages/ShoppingPage.tsx` shows it. What it adds up comes from the recipes of the week.

## Risks

Grams and spoons cannot be added up.

## Requirements

### REQ-001: Each thing once

It is [what the story asks for](../../docs/stories/shopping.md#req-1-add-up-what-repeats).

- AC-001: when two dinners need the same thing in the same unit, the list shall have it once with the sum
  - Test: src/lib/quantities.test.ts::adds up what repeats
  - Code: src/lib/quantities.ts::addUp
- AC-002: when two dinners need the same thing in units that cannot be added up, the list shall have it twice
  - Code: src/lib/quantities.ts::addUp

### REQ-002: It is read in a shop

- AC-003 [manual]: the list reads well on a phone held in one hand
  - Code: src/pages/ShoppingPage.tsx
