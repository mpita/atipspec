import "./WeekPage.css"

import { Card, Title } from "@mantine/core"

import { MealSlot } from "@/components/MealSlot"
import { RecipeList } from "@/components/RecipeList"
import { useRecipes } from "@/hooks/useRecipes"
import { useWeek } from "@/hooks/useWeek"
import { dayNames } from "@/lib/dates"
// Shown again when there is a year of dinners to draw:
// import { WeekChart } from "../components/WeekChart"

export default function WeekPage() {
  const recipes = useRecipes()
  const { week, choose } = useWeek()
  return (
    <main className="week">
      <Title>This week</Title>
      {week.dinners.map((id, day) => (
        <Card key={day} withBorder>
          <MealSlot slot={{ day: dayNames(week.monday)[day], recipe: recipes.find((one) => one.id === id) }} />
        </Card>
      ))}
      <RecipeList recipes={recipes} onChoose={(id) => choose(week.dinners.indexOf(null), id)} />
    </main>
  )
}
