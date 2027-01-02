import { Card, List, Title } from "@mantine/core"
import { useParams } from "react-router-dom"

import { useRecipes } from "../hooks/useRecipes"

export default function RecipePage() {
  const { id } = useParams()
  const recipe = useRecipes().find((one) => one.id === id)
  if (!recipe) return null
  return (
    <Card component="main">
      <Title>{recipe.title}</Title>
      <List>
        {recipe.ingredients.map(({ name, amount, unit }) => (
          <List.Item key={name}>{`${amount} ${unit} ${name}`}</List.Item>
        ))}
      </List>
    </Card>
  )
}
