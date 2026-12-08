import { useState } from 'react'
import { createFinanceDealFromTender } from './api'

export function useTenderFinanceDeal(tender, onFinanceDealOpen) {
  const [financeTransferStatus, setFinanceTransferStatus] = useState('')
  const [transferringToFinance, setTransferringToFinance] = useState(false)

  function transferToFinanceReport() {
    if (tender.finance_deal?.id) {
      onFinanceDealOpen?.(tender.finance_deal.id)
      return
    }
    setTransferringToFinance(true)
    setFinanceTransferStatus('')
    createFinanceDealFromTender(tender)
      .then((payload) => {
        setFinanceTransferStatus(payload.message || 'Финансовая сделка создана.')
        onFinanceDealOpen?.(payload.deal?.id)
      })
      .catch((error) => setFinanceTransferStatus(error.message))
      .finally(() => setTransferringToFinance(false))
  }

  return {
    financeTransferStatus,
    transferringToFinance,
    transferToFinanceReport,
  }
}
