import type { Metadata } from 'next'
import './globals.css'

export const metadata: Metadata = {
  title: 'Pramana | Why We Built It',
  description: 'A separate website explaining the mission, value, and purpose behind Pramana.',
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  )
}
