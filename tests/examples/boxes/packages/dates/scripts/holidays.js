import { mkdirSync, writeFileSync } from "node:fs"

const answer = await fetch(process.env.COUNCIL_HOLIDAYS)
const holidays = await answer.json()
mkdirSync("src/generated", { recursive: true })
writeFileSync("src/generated/holidays.json", JSON.stringify(holidays.map((one) => one.date)) + "\n")
