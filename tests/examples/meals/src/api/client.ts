const SERVICE = import.meta.env.VITE_RECIPES ?? "https://recipes.example"

export async function ask<Answer>(path: string): Promise<Answer> {
  const answer = await fetch(SERVICE + path)
  if (!answer.ok) throw new Error(`The recipe service answered ${answer.status}`)
  return answer.json()
}
