# Vegetable boxes

People order a box of vegetables for the week, and the drivers take all of them round on one day.

```bash
npm install
npm run build
npm test
```

## Where things are

- `packages/routes` puts the stops of a day in order, so that a van drives as little as it can.
- `apps/shop` is where people order.
- `docs/how-it-is-built.md` says why it is made like this.

What is in `packages/` is compiled to `dist/`, and the rest imports it by its name.
