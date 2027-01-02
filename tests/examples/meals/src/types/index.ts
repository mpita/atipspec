export type Unit = "g" | "ml" | "piece" | "spoon"
export type Ingredient = { name: string; amount: number; unit: Unit }
export type Recipe = { id: string; title: string; ingredients: Ingredient[] }

/** For each day, from Monday, the recipe of its dinner. */
export type Week = { monday: string; dinners: (string | null)[] }

/** What a Card of the week shows: a day and, if it has one, its dinner. */
export type Slot = { day: string; recipe?: Recipe }
