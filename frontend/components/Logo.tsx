interface LogoMarkProps {
  className?: string
  /** Draw the mark in once when it appears */
  animated?: boolean
}

/** A "P" built from an opening citation bracket, with the cited source as the dot. Decorative: put the name beside it. */
export function LogoMark({ className = 'h-7 w-7', animated = false }: LogoMarkProps) {
  return (
    <svg viewBox="0 0 64 64" className={`shrink-0 ${animated ? 'logo-draw' : ''} ${className}`} aria-hidden="true">
      <path
        d="M29 55H17V9H33A15 15 0 0 1 33 39H30"
        pathLength={1}
        className="fill-none stroke-accent"
        strokeWidth={7}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx={33} cy={24} r={5.5} className="fill-cite" />
    </svg>
  )
}

export default function Logo() {
  return (
    <span className="flex items-center gap-2">
      <LogoMark />
      <span className="font-serif text-2xl font-semibold tracking-tight">Pramana</span>
    </span>
  )
}
