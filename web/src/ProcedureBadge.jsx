import { procedureBadgeLabel, procedureBadgeTitle, procedureShortLabel, procedureTone } from './procedureDisplay'

export function ProcedureBadge({ compact = false, tender }) {
  const label = compact ? procedureShortLabel(tender) : procedureBadgeLabel(tender)
  const tone = procedureTone(tender)

  return (
    <span aria-label={`Тип процедуры: ${procedureBadgeLabel(tender)}`} className={`procedure-chip ${tone}`} title={procedureBadgeTitle(tender)}>
      {label}
    </span>
  )
}
