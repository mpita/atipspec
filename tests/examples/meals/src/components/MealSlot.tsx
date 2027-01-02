import { Card, Text } from "@mantine/core"
import { Link } from "react-router-dom"

import type { Slot } from "../types"

export function MealSlot({ slot }: { slot: Slot }) {
  return (
    <Card.Section>
      <Text size="sm">{slot.day}</Text>
      {slot.recipe ? <Link to={`/recipes/${slot.recipe.id}`}>{slot.recipe.title}</Link> : <Text>Nothing yet</Text>}
    </Card.Section>
  )
}
