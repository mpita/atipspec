import { useEffect, useState } from "react"

import { allRecipes } from "@/api/recipes"
import type { Recipe } from "@/types"

export function useRecipes(): Recipe[] {
  const [recipes, setRecipes] = useState<Recipe[]>([])
  useEffect(() => {
    allRecipes().then(setRecipes)
  }, [])
  return recipes
}
