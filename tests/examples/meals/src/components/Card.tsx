import "./Card.css"

import type { ReactNode } from "react"

/** A recipe that can be touched. Mantine's own does not turn over. */
export function Card({ front, back, onTouch }: { front: ReactNode; back: ReactNode; onTouch: () => void }) {
  return (
    <button className="card" onClick={onTouch}>
      <span className="front">{front}</span>
      <span className="back">{back}</span>
    </button>
  )
}
