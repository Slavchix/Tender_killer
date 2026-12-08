import { CalendarDays, ExternalLink, FileSpreadsheet, History, RefreshCcw } from 'lucide-react'
import { TenderMarketStateImport } from './TenderMarketStateImport'

export function TenderDetailActions({
  tender,
  financeTransferStatus,
  transferringToFinance,
  onFinanceTransfer,
  refreshingDetails,
  onRefreshDetails,
  marketImportText,
  importingMarketState,
  onMarketImportTextChange,
  onMarketStateImport,
}) {
  const historyTotal = Number(tender.customer_history?.total ?? tender.customer_risk_profile?.history?.total ?? 0)
  const hasCustomerHistory = historyTotal > 0 || tender.customer_history?.status === 'needs_customer_identity'
  const hasCustomerPlans = Boolean(tender.customer_purchase_plans?.links?.some((link) => link?.url))

  function showCustomerHistory() {
    if (typeof document === 'undefined') return
    const panel = document.querySelector('[data-customer-history-panel]')
    if (!panel) return
    panel.open = true
    panel.scrollIntoView({ behavior: 'smooth', block: 'center' })
    panel.classList.add('highlight')
    window.setTimeout(() => panel.classList.remove('highlight'), 1400)
  }

  function showCustomerPlans() {
    if (typeof document === 'undefined') return
    const panel = document.querySelector('[data-customer-plans-panel]')
    if (!panel) return
    panel.open = true
    panel.scrollIntoView({ behavior: 'smooth', block: 'center' })
    panel.classList.add('highlight')
    window.setTimeout(() => panel.classList.remove('highlight'), 1400)
  }

  return (
    <div className="detail-actions" aria-label="Действия с закупкой">
      <div className="details-action-group primary-actions">
        <a className="detail-action primary" href={tender.url} target="_blank" rel="noreferrer">
          <ExternalLink size={15} /> Источник
        </a>
        {hasCustomerHistory && (
          <button onClick={showCustomerHistory} type="button">
            <History size={15} /> История заказчика
          </button>
        )}
        {hasCustomerPlans && (
          <button onClick={showCustomerPlans} type="button">
            <CalendarDays size={15} /> Планы заказчика
          </button>
        )}
        <button disabled={refreshingDetails} onClick={() => onRefreshDetails()} type="button">
          <RefreshCcw size={15} /> {refreshingDetails ? 'Обновляю' : 'Обновить'}
        </button>
        <button disabled={transferringToFinance} onClick={onFinanceTransfer} type="button">
          <FileSpreadsheet size={15} />
          {tender.finance_deal?.id
            ? 'Открыть в финансовой отчетности'
            : transferringToFinance
              ? 'Переношу'
              : 'Перенести в финансовую отчетность'}
        </button>
      </div>
      {financeTransferStatus && <div className="detail-action-status">{financeTransferStatus}</div>}
      <TenderMarketStateImport
        value={marketImportText}
        importing={importingMarketState}
        onChange={onMarketImportTextChange}
        onImport={onMarketStateImport}
      />
    </div>
  )
}
