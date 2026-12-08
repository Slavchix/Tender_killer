import { ExternalLink, History } from 'lucide-react'
import { sourceLabels } from './constants'
import { formatDate, formatMoney, formatSignedPercent } from './formatters'
import { Info } from './TenderDetailsShared'

export function TenderCustomerHistoryPanel({ tender, defaultOpen = false }) {
  const history = tender.customer_history || {}
  const riskHistory = tender.customer_risk_profile?.history || {}
  const summary = history.summary || {}
  const total = Number(history.total ?? riskHistory.total ?? 0)
  const recent = (history.recent?.length ? history.recent : riskHistory.recent) || []
  const similar = history.similar || []
  const signals = history.signals || []

  if (!total && history.status !== 'needs_customer_identity') return null

  return (
    <details className="customer-history-panel" data-customer-history-panel open={defaultOpen}>
      <summary>
        <span><History size={15} /> История закупок заказчика</span>
        <strong>{total ? `${total} закупок` : 'нет истории'}</strong>
      </summary>
      <div className="customer-history-body">
        <div className="customer-history-metrics">
          <Info label="Совпадение" value={history.identity?.label || 'заказчик'} />
          <Info label="Без участников" value={summary.no_participants_count || 0} />
          <Info label="Медиана НМЦК" value={formatMoney(summary.median_price)} />
          <Info label="К текущей НМЦК" value={formatHistoryDelta(summary.current_to_median_delta_percent)} />
        </div>
        {!!signals.length && (
          <div className="customer-history-signals">
            {signals.slice(0, 3).map((signal) => (
              <span key={signal}>{signal}</span>
            ))}
          </div>
        )}
        {!!similar.length && (
          <HistoryList title="Похожие закупки" items={similar.slice(0, 4)} compact />
        )}
        {!!recent.length && (
          <HistoryList title="Последние закупки" items={recent.slice(0, 6)} />
        )}
      </div>
    </details>
  )
}

function HistoryList({ title, items, compact = false }) {
  return (
    <div className={`customer-history-list ${compact ? 'compact' : ''}`}>
      <span className="customer-history-list-title">{title}</span>
      {items.map((item) => (
        <article className="customer-history-item" key={`${item.source}-${item.external_id}`}>
          <div>
            <strong>{item.title || 'закупка без названия'}</strong>
            <p>
              {(sourceLabels[item.source] || item.source || 'площадка')}{' · '}
              {formatDate(item.deadline_at || item.published_at || item.updated_at)}{' · '}
              {statusLabel(item.status_normalized, item.status)}
            </p>
          </div>
          <div className="customer-history-item-side">
            <strong>{formatMoney(item.price)}</strong>
            <span>{marketStateLabel(item.market_state)}</span>
            {item.url && (
              <a href={item.url} rel="noreferrer" target="_blank" aria-label="Открыть закупку">
                <ExternalLink size={14} />
              </a>
            )}
          </div>
        </article>
      ))}
    </div>
  )
}

function formatHistoryDelta(value) {
  if (value === null || value === undefined || value === '') return 'нет сравнения'
  const number = Number(value)
  if (!Number.isFinite(number)) return 'нет сравнения'
  if (number === 0) return 'как медиана'
  return formatSignedPercent(number)
}

function statusLabel(normalized, rawStatus) {
  return {
    active: 'активная',
    completed: 'завершена',
  }[normalized] || rawStatus || 'статус не указан'
}

function marketStateLabel(marketState = {}) {
  if (marketState.status === 'has_current_offer') return 'есть ставка'
  if (marketState.status === 'no_participants') return 'участников нет'
  if (marketState.status === 'participants_without_public_price') return 'есть участники'
  return 'рынок неясен'
}
