'use client'

import { Moon, Sun } from 'lucide-react'
import { useTheme } from '@/app/ThemeProvider'

export default function ThemeToggle() {
  const { toggleTheme } = useTheme()

  // Both icons are rendered and CSS picks one, so the server and browser markup match
  return (
    <button type="button" onClick={toggleTheme} className="icon-button" aria-label="Switch between light and dark theme" title="Switch theme">
      <Moon className="h-[18px] w-[18px] dark:hidden" />
      <Sun className="hidden h-[18px] w-[18px] dark:block" />
    </button>
  )
}
