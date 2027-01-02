import type { Recipe } from "@/types"

import { Card } from "./Card"

export function RecipeList({ recipes, onChoose }: { recipes: Recipe[]; onChoose: (id: string) => void }) {
  return (
    <section>
      {recipes.map((recipe) => (
        <Card
          key={recipe.id}
          front={recipe.title}
          back={recipe.ingredients.map((one) => one.name).join(", ")}
          onTouch={() => onChoose(recipe.id)}
        />
      ))}
    </section>
  )
}
