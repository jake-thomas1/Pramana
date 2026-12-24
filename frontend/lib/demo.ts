import type { UploadedSource } from '@/app/page'

/** Set at build time. The public demo answers from three bundled reports and takes no uploads. */
export const isDemo = process.env.NEXT_PUBLIC_DEMO === '1'

const report = (id: string, name: string, size: number, documentId: string): UploadedSource => ({
  id: `default-${id}`,
  name,
  size,
  status: 'completed',
  uploadedAt: 'Sample report',
  previewUrl: `/demo/${id}.pdf`,
  documentId,
})

export const demoSources: UploadedSource[] = [
  report('earnings-presentation', 'Adani Enterprises Q2 FY26 earnings presentation.pdf', 2523226, 'AEL_Earnings_Presentation_Q2-FY26_copy'),
  report('press-release', 'Adani Enterprises Q2 FY26 press release.pdf', 239065, 'AEL_Press_Release_Q2_FY26_copy'),
  report('board-outcome', 'Adani Enterprises board meeting outcome, Nov 2025.pdf', 3783294, 'AELBoardoutcome041120251_copy'),
]
