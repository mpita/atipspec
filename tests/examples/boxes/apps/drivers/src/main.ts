import { format } from "date-fns"

import { today } from "~/today.js"

const { day, lines } = await today(new Date())
console.log(format(day, "EEEE d MMMM"))
console.log(lines.join("\n"))
