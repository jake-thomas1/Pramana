import type { Metadata } from 'next'
import '@fontsource-variable/instrument-sans'
import '@fontsource-variable/source-serif-4'
import './globals.css'
import { ThemeProvider } from '@/app/ThemeProvider'

export const metadata: Metadata = {
  title: 'Pramana - RAG Assistant',
  description: 'Ask questions about your documents and check every answer against its source page',
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body>
        <ThemeProvider>{children}</ThemeProvider>
      </body>
    </html>
  )
}
