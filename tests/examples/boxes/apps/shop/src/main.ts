/** Where people order the box of the week. */
import { createServer } from "node:http"

import { weekOf } from "@boxes/dates"
import { ordersOf, takeOrder } from "@shop/orders"

const language = process.env.SHOP_LANGUAGE ?? "en"
const { default: messages } = await import(`./messages/${language}.ts`)

createServer(async (request, response) => {
  const url = new URL(request.url ?? "/", "http://shop")
  if (request.method === "POST") {
    let sent = ""
    for await (const part of request) sent += part
    const { cents, day } = takeOrder(JSON.parse(sent))
    response.writeHead(201).end(messages.thanks(cents, day))
  } else {
    response.end(JSON.stringify(ordersOf(weekOf(new Date(url.searchParams.get("monday") ?? "")))))
  }
}).listen(8080)
