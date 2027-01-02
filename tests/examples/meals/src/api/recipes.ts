import type { Recipe } from "@/types"

import { load, save } from "../lib/storage"
import { ask } from "./client"

/** The last ones that arrived, when there is no connection. */
export async function allRecipes(): Promise<Recipe[]> {
  try {
    const recipes = await ask<Recipe[]>("/recipes")
    save("recipes", recipes)
    return recipes
  } catch {
    return load("recipes", [])
  }
}
