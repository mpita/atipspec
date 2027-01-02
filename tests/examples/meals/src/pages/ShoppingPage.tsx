import { Card, Checkbox } from "@mantine/core"

import { useRecipes } from "@/hooks/useRecipes"
import { useWeek } from "@/hooks/useWeek"
import { addUp } from "@/lib/quantities"

export default function ShoppingPage() {
  const recipes = useRecipes()
  const { week } = useWeek()
  const chosen = recipes.filter((recipe) => week.dinners.includes(recipe.id))
  return (
    <Card component="main">
      {addUp(chosen.flatMap((recipe) => recipe.ingredients)).map(({ name, amount, unit }) => (
        <Checkbox key={name + unit} label={`${name}: ${amount} ${unit}`} />
      ))}
    </Card>
  )
}
