import { Link } from "react-router-dom"

import { LINKS } from "../App"
import logo from "@/assets/logo.svg"

export function Header() {
  return (
    <header>
      <img src={logo} alt="" width={32} />
      {Object.entries(LINKS).map(([path, name]) => (
        <Link key={path} to={path}>
          {name}
        </Link>
      ))}
    </header>
  )
}
