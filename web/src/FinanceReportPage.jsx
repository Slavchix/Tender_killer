import { useEffect, useMemo, useState } from 'react'
import {
  ArrowDownLeft,
  ArrowUpRight,
  BriefcaseBusiness,
  Building2,
  CalendarDays,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  LayoutDashboard,
  Plus,
  RefreshCcw,
  Trash2,
  WalletCards,
} from 'lucide-react'
import {
  addFinancePartnerOperation,
  addFinanceOperation,
  addGeneralFinanceOperation,
  createFinancePartner,
  deleteFinanceOperation,
  fetchFinanceDeal,
  fetchFinanceDeals,
  fetchFinanceOperations,
  fetchFinancePartners,
  fetchFinanceSummary,
  fetchFinanceTaxSettings,
  financeExportUrl,
  financeTemplateUrl,
  refreshFinanceDealSnapshot,
  updateFinanceDeal,
  updateFinanceTaxSettings,
} from './api'
import { formatDate, formatMoney } from './formatters'

const financeStatusLabels = {
  created: 'Создана',
  contract_signed: 'Контракт',
  purchased: 'Закупили',
  supplied: 'Поставили',
  accepted: 'Принято',
  waiting_payment: 'Ждем оплату',
  paid: 'Оплачено',
  closed: 'Закрыта',
  loss: 'Убыток',
  cancelled: 'Отмена',
}

const operationTypeLabels = {
  income: 'Доход',
  expense: 'Расход',
  tax: 'Налог',
  contribution: 'Взнос',
  fee: 'Комиссия',
  adjustment: 'Корректировка',
}

const categoryLabels = {
  contract_payment: 'Оплата контракта',
  goods: 'Товар',
  logistics: 'Логистика',
  unloading: 'Разгрузка',
  lifting: 'Подъем',
  packaging: 'Упаковка',
  certification: 'Сертификация',
  documents: 'Документы',
  bank_fee: 'Банк',
  bank_service: 'Банковское обслуживание',
  platform_fee: 'Площадка',
  contract_security: 'Обеспечение контракта',
  independent_guarantee: 'Независимая гарантия',
  guarantee: 'Гарантия',
  accounting: 'Бухгалтерия',
  software: 'Софт',
  electronic_signature: 'ЭЦП',
  server: 'Сервер',
  domain: 'Домен',
  communications: 'Связь',
  legal: 'Юристы',
  advertising: 'Реклама',
  office: 'Офис',
  tender_killer_development: 'Разработка Tender Killer',
  replacement: 'Замена',
  penalty: 'Штраф',
  risk_reserve: 'Резерв',
  tax_usn: 'УСН',
  insurance_contribution: 'Взносы',
  other_overhead: 'Прочий общий расход',
  other: 'Прочее',
}

const partnerOperationLabels = {
  start_contribution: 'Стартовый взнос',
  additional_investment: 'Доп. вложение',
  partner_loan: 'Заем партнера',
  loan_repayment: 'Возврат займа',
  personal_expense: 'Личный расход',
  reimbursement: 'Компенсация',
  profit_distribution: 'Распределение прибыли',
  withdrawal: 'Вывод средств',
}

const periodOptions = [
  { value: 'month', label: 'Месяц' },
  { value: 'quarter', label: 'Квартал' },
  { value: 'halfyear', label: 'Полгода' },
  { value: 'year', label: 'Год' },
  { value: 'all', label: 'Все' },
]

const initialOperation = {
  operation_type: 'expense',
  category: 'goods',
  amount_plan: '',
  amount_fact: '',
  operation_date_plan: '',
  operation_date_fact: '',
  counterparty: '',
  comment: '',
}

const initialGeneralOperation = {
  operation_type: 'expense',
  category: 'other_overhead',
  amount_plan: '',
  amount_fact: '',
  operation_date_plan: '',
  operation_date_fact: '',
  counterparty: '',
  comment: '',
}

const initialPartnerDraft = {
  name: '',
  share_percent: '',
}

const initialPartnerOperation = {
  partner_id: '',
  operation_type: 'additional_investment',
  amount: '',
  operation_date: '',
  comment: '',
}

export function FinanceReportPage({ focusDealId, onFocusConsumed }) {
  const [summary, setSummary] = useState(null)
  const [deals, setDeals] = useState([])
  const [selectedDealId, setSelectedDealId] = useState(null)
  const [selectedDeal, setSelectedDeal] = useState(null)
  const [allOperations, setAllOperations] = useState([])
  const [calendarOperations, setCalendarOperations] = useState([])
  const [partnersPayload, setPartnersPayload] = useState({ partners: [], totals: {} })
  const [taxSettings, setTaxSettings] = useState(null)
  const [period, setPeriod] = useState('year')
  const [activeTab, setActiveTab] = useState('deals')
  const [companySection, setCompanySection] = useState('taxes')
  const [loading, setLoading] = useState(false)
  const [detailLoading, setDetailLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [operationDraft, setOperationDraft] = useState(initialOperation)
  const [generalOperationDraft, setGeneralOperationDraft] = useState(initialGeneralOperation)
  const [partnerDraft, setPartnerDraft] = useState(initialPartnerDraft)
  const [partnerOperationDraft, setPartnerOperationDraft] = useState(initialPartnerOperation)
  const [taxDraft, setTaxDraft] = useState({})

  const periodParams = useMemo(() => buildPeriodParams(period), [period])

  useEffect(() => {
    loadFinance()
  }, [period])

  useEffect(() => {
    if (!focusDealId) return
    setSelectedDealId(focusDealId)
    setActiveTab('deals')
    loadDeal(focusDealId)
    onFocusConsumed?.()
  }, [focusDealId])

  function loadFinance() {
    setLoading(true)
    setError('')
    const operationParams = new URLSearchParams(periodParams)
    operationParams.set('limit', '500')
    const calendarParams = new URLSearchParams()
    calendarParams.set('limit', '500')
    const year = new Date().getFullYear()
    return Promise.all([
      fetchFinanceSummary(periodParams),
      fetchFinanceDeals(periodParams),
      fetchFinanceOperations(operationParams),
      fetchFinanceOperations(calendarParams),
      fetchFinancePartners(),
      fetchFinanceTaxSettings(year),
    ])
      .then(([summaryPayload, dealsPayload, operationsPayload, calendarPayload, partnersResult, taxResult]) => {
        setSummary(summaryPayload)
        setDeals(dealsPayload.deals || [])
        const operations = operationsPayload.operations || []
        setAllOperations(operations)
        setCalendarOperations(calendarPayload.operations || [])
        setPartnersPayload(partnersResult || { partners: [], totals: {} })
        setTaxSettings(taxResult)
        setTaxDraft(taxResult?.settings || {})
        if (partnersResult?.partners?.length && !partnerOperationDraft.partner_id) {
          setPartnerOperationDraft((current) => ({
            ...current,
            partner_id: current.partner_id || partnersResult.partners[0].id,
          }))
        }
        const nextSelected = selectedDealId || focusDealId || dealsPayload.deals?.[0]?.id
        if (nextSelected) {
          setSelectedDealId(nextSelected)
          return loadDeal(nextSelected)
        }
        setSelectedDeal(null)
        return null
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false))
  }

  function loadDeal(dealId) {
    if (!dealId) return Promise.resolve(null)
    setDetailLoading(true)
    return fetchFinanceDeal(dealId)
      .then((payload) => {
        setSelectedDeal(payload)
        setSelectedDealId(payload.deal?.id || dealId)
        return payload
      })
      .catch((err) => setError(err.message))
      .finally(() => setDetailLoading(false))
  }

  function selectDeal(dealId) {
    setSelectedDealId(dealId)
    loadDeal(dealId)
  }

  function saveDealPatch(payload) {
    if (!selectedDealId) return Promise.resolve()
    setSaving(true)
    setError('')
    return updateFinanceDeal(selectedDealId, payload)
      .then((updated) => {
        setSelectedDeal(updated)
        return loadFinance()
      })
      .catch((err) => setError(err.message))
      .finally(() => setSaving(false))
  }

  function refreshSnapshot() {
    if (!selectedDealId) return
    setSaving(true)
    refreshFinanceDealSnapshot(selectedDealId)
      .then((updated) => {
        setSelectedDeal(updated)
        return loadFinance()
      })
      .catch((err) => setError(err.message))
      .finally(() => setSaving(false))
  }

  function markAccepted() {
    const expected = selectedDeal?.calculated_summary?.revenue_confirmed_or_expected
      || selectedDeal?.deal?.contract_price_plan
      || 0
    saveDealPatch({
      finance_status: 'accepted',
      contract_price_confirmed: expected,
      is_goods_supplied: true,
      is_acceptance_signed: true,
      revenue_recognized_at: todayIsoDate(),
    })
  }

  function markPaid() {
    const expected = selectedDeal?.calculated_summary?.revenue_confirmed_or_expected
      || selectedDeal?.deal?.contract_price_confirmed
      || selectedDeal?.deal?.contract_price_plan
      || 0
    saveDealPatch({
      finance_status: 'paid',
      contract_price_confirmed: expected,
      contract_price_paid: expected,
      is_payment_received: true,
      payment_received_at: todayIsoDate(),
    })
  }

  function submitOperation(event) {
    event.preventDefault()
    if (!selectedDealId) return
    setSaving(true)
    addFinanceOperation(selectedDealId, operationDraft)
      .then((updated) => {
        setOperationDraft(initialOperation)
        setSelectedDeal(updated)
        return loadFinance()
      })
      .catch((err) => setError(err.message))
      .finally(() => setSaving(false))
  }

  function submitGeneralOperation(event) {
    event.preventDefault()
    setSaving(true)
    setError('')
    addGeneralFinanceOperation(generalOperationDraft)
      .then(() => {
        setGeneralOperationDraft(initialGeneralOperation)
        return loadFinance()
      })
      .catch((err) => setError(err.message))
      .finally(() => setSaving(false))
  }

  function submitPartner(event) {
    event.preventDefault()
    setSaving(true)
    setError('')
    createFinancePartner(partnerDraft)
      .then(() => {
        setPartnerDraft(initialPartnerDraft)
        return loadFinance()
      })
      .catch((err) => setError(err.message))
      .finally(() => setSaving(false))
  }

  function submitPartnerOperation(event) {
    event.preventDefault()
    if (!partnerOperationDraft.partner_id) return
    setSaving(true)
    setError('')
    addFinancePartnerOperation(partnerOperationDraft.partner_id, partnerOperationDraft)
      .then(() => {
        setPartnerOperationDraft({
          ...initialPartnerOperation,
          partner_id: partnerOperationDraft.partner_id,
        })
        return loadFinance()
      })
      .catch((err) => setError(err.message))
      .finally(() => setSaving(false))
  }

  function submitTaxSettings(event) {
    event.preventDefault()
    const year = taxSettings?.year || new Date().getFullYear()
    setSaving(true)
    setError('')
    updateFinanceTaxSettings(year, taxDraft)
      .then((result) => {
        setTaxSettings(result)
        setTaxDraft(result?.settings || {})
        return loadFinance()
      })
      .catch((err) => setError(err.message))
      .finally(() => setSaving(false))
  }

  function removeOperation(operationId) {
    if (!operationId) return
    setSaving(true)
    deleteFinanceOperation(operationId)
      .then((updated) => {
        setSelectedDeal(updated)
        return loadFinance()
      })
      .catch((err) => setError(err.message))
      .finally(() => setSaving(false))
  }

  const exportUrl = financeExportUrl(periodParams)
  const upcomingPayments = useMemo(
    () => buildUpcomingPayments(calendarOperations, deals),
    [calendarOperations, deals],
  )
  const expensesTotal = Number(summary?.expenses_fact || 0) + Number(summary?.overhead_expenses_fact || 0)

  return (
    <section className="finance-page">
      <div className="finance-toolbar">
        <div>
          <div className="eyebrow">Финансы</div>
          <h2>Финансовая отчетность</h2>
          <p>Деньги по выигранным и исполняемым тендерам.</p>
        </div>
        <div className="finance-toolbar-actions">
          <select value={period} onChange={(event) => setPeriod(event.target.value)}>
            {periodOptions.map((option) => (
              <option key={option.value} value={option.value}>{option.label}</option>
            ))}
          </select>
          <button className="icon-button" disabled={loading} onClick={loadFinance} title="Обновить финансы" type="button">
            <RefreshCcw size={18} />
          </button>
        </div>
      </div>

      {error && <div className="error-box">{error}</div>}

      <div className="finance-kpi-grid">
        <FinanceKpi label="Получено" value={summary?.revenue_paid} />
        <FinanceKpi label="Потрачено" value={expensesTotal} />
        <FinanceKpi label="К получению" value={summary?.receivables} />
        <FinanceKpi label="Ожидаемая прибыль" value={summary?.net_profit_expected} tone="success" />
        <FinanceKpi label="Налоги к уплате" value={summary?.tax_due_by_cash_income} tone="warning" />
      </div>

      <div className="finance-tabs" role="tablist">
        {[
          ['overview', 'Обзор', LayoutDashboard],
          ['deals', 'Сделки', BriefcaseBusiness],
          ['money', 'Деньги', WalletCards],
          ['company', 'Компания', Building2],
        ].map(([id, label, Icon]) => (
          <button
            className={activeTab === id ? 'active' : ''}
            key={id}
            onClick={() => setActiveTab(id)}
            type="button"
          >
            <Icon size={16} /> {label}
          </button>
        ))}
      </div>

      {activeTab === 'overview' && (
        <FinanceOverviewTab deals={deals} summary={summary} upcomingPayments={upcomingPayments} />
      )}

      {activeTab === 'deals' && (
        <div className="finance-workspace">
          <FinanceDealsTable deals={deals} loading={loading} onSelectDeal={selectDeal} selectedDealId={selectedDealId} />
          <FinanceDealDetails
            detail={selectedDeal}
            detailLoading={detailLoading}
            operationDraft={operationDraft}
            saving={saving}
            onAccepted={markAccepted}
            onDraftChange={setOperationDraft}
            onPaid={markPaid}
            onPaymentDueChange={(paymentDueAt) => saveDealPatch({ payment_due_at: paymentDueAt || null })}
            onRefreshSnapshot={refreshSnapshot}
            onRemoveOperation={removeOperation}
            onSubmitOperation={submitOperation}
            onStatusChange={(status) => saveDealPatch({ finance_status: status })}
          />
        </div>
      )}

      {activeTab === 'money' && (
        <FinanceMoneyTab
          deals={deals}
          draft={generalOperationDraft}
          operations={allOperations}
          saving={saving}
          onDraftChange={setGeneralOperationDraft}
          onRemoveOperation={removeOperation}
          onSubmit={submitGeneralOperation}
        />
      )}
      {activeTab === 'company' && (
        <FinanceCompanyTab
          activeSection={companySection}
          exportUrl={exportUrl}
          partnerDraft={partnerDraft}
          partnerOperationDraft={partnerOperationDraft}
          partnersPayload={partnersPayload}
          saving={saving}
          summary={summary}
          taxDraft={taxDraft}
          taxSettings={taxSettings}
          onPartnerDraftChange={setPartnerDraft}
          onPartnerOperationDraftChange={setPartnerOperationDraft}
          onSectionChange={setCompanySection}
          onSubmitPartner={submitPartner}
          onSubmitPartnerOperation={submitPartnerOperation}
          onSubmitTaxSettings={submitTaxSettings}
          onTaxDraftChange={setTaxDraft}
        />
      )}
    </section>
  )
}

function FinanceKpi({ label, value, tone = '', plain = false }) {
  return (
    <div className={`finance-kpi ${tone}`}>
      <span>{label}</span>
      <strong>{plain ? value : formatMoney(value || 0)}</strong>
    </div>
  )
}

function FinanceDealsTable({ deals, loading, onSelectDeal, selectedDealId }) {
  if (loading && !deals.length) return <div className="empty-state">Загружаю финансовые сделки...</div>
  if (!deals.length) {
    return (
      <div className="finance-table-panel empty">
        Здесь появятся тендеры, которые вы выиграли или перенесли в финансовую отчетность.
      </div>
    )
  }
  return (
    <div className="finance-table-panel">
      <table className="finance-table">
        <thead>
          <tr>
            <th>Сделка</th>
            <th>Статус</th>
            <th>Контракт</th>
            <th>Получено</th>
            <th>Потрачено</th>
            <th>Прибыль</th>
            <th>Следующее</th>
          </tr>
        </thead>
        <tbody>
          {deals.map((deal) => {
            const summary = deal.calculated_summary || {}
            return (
              <tr
                className={selectedDealId === deal.id ? 'selected' : ''}
                key={deal.id}
                onClick={() => onSelectDeal(deal.id)}
              >
                <td>
                  <strong>{deal.title || 'Без названия'}</strong>
                  <small>{deal.deal_code || `#${deal.id}`} · {deal.customer_name || 'заказчик не указан'}</small>
                </td>
                <td>
                  <span className={`finance-status ${deal.finance_status}`}>{financeStatusLabels[deal.finance_status] || deal.finance_status}</span>
                  <small>{deal.payment_due_at ? `оплата ${formatFinanceDate(deal.payment_due_at)}` : 'дата оплаты не указана'}</small>
                </td>
                <td>{formatMoney(summary.revenue_confirmed_or_expected)}</td>
                <td>
                  {formatMoney(summary.revenue_paid)}
                  {Number(summary.receivables || 0) > 0 && <small>долг {formatMoney(summary.receivables)}</small>}
                </td>
                <td>
                  {formatMoney(summary.expenses_fact)}
                  {Number(summary.expenses_plan || 0) > Number(summary.expenses_fact || 0) && (
                    <small>план {formatMoney(summary.expenses_plan)}</small>
                  )}
                </td>
                <td>
                  <strong>{formatMoney(summary.net_profit_expected)}</strong>
                  <small>{formatPercent(calculateDealMargin(summary))}</small>
                </td>
                <td>{dealNextAction(deal)}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function FinanceDealDetails({
  detail,
  detailLoading,
  operationDraft,
  saving,
  onAccepted,
  onDraftChange,
  onPaid,
  onPaymentDueChange,
  onRefreshSnapshot,
  onRemoveOperation,
  onStatusChange,
  onSubmitOperation,
}) {
  if (detailLoading) return <div className="finance-detail-panel">Открываю сделку...</div>
  if (!detail?.deal) return <div className="finance-detail-panel">Выбери сделку, чтобы увидеть позиции и операции.</div>
  const { deal, calculated_summary: summary = {}, snapshots_summary: snapshot = {}, positions = [], operations = [] } = detail
  return (
    <div className="finance-detail-panel">
      <div className="finance-detail-header">
        <div>
          <span className="eyebrow">{deal.deal_code || `Сделка #${deal.id}`}</span>
          <h3>{deal.title}</h3>
          <p>{deal.customer_name || 'заказчик не указан'}</p>
        </div>
        <div className="finance-detail-controls">
          <label className="finance-form-field">
            <span>Статус</span>
            <select value={deal.finance_status || 'created'} onChange={(event) => onStatusChange(event.target.value)}>
              {Object.entries(financeStatusLabels).map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
          </label>
          <label className="finance-form-field">
            <span>Оплата до</span>
            <input
              disabled={saving}
              type="date"
              value={String(deal.payment_due_at || '').slice(0, 10)}
              onChange={(event) => onPaymentDueChange(event.target.value)}
            />
          </label>
        </div>
      </div>

      <div className="finance-detail-actions">
        <button disabled={saving} onClick={onAccepted} type="button">
          <CheckCircle2 size={16} /> Товар принят
        </button>
        <button disabled={saving} onClick={onPaid} type="button">
          <WalletCards size={16} /> Оплата получена
        </button>
        <button disabled={saving} onClick={onRefreshSnapshot} type="button">
          <RefreshCcw size={16} /> Обновить снимок экономики
        </button>
      </div>

      <div className="finance-mini-grid">
        <FinanceMini label="Сумма сделки" value={formatMoney(summary.revenue_confirmed_or_expected)} />
        <FinanceMini label="Дебиторка" value={formatMoney(summary.receivables)} />
        <FinanceMini label="Расходы факт" value={formatMoney(summary.expenses_fact)} />
        <FinanceMini label="Налог по оплате" value={formatMoney(summary.tax_due_by_cash_income)} />
        <FinanceMini label="Чистая ожидаемая" value={formatMoney(summary.net_profit_expected)} />
        <FinanceMini label="Снимок" value={snapshot.snapshot_at ? formatDate(snapshot.snapshot_at) : 'есть'} />
      </div>

      <section className="finance-subsection">
        <h4>Позиции</h4>
        {positions.length ? (
          <div className="finance-position-list">
            {positions.map((position) => (
              <div className="finance-position-row" key={position.id}>
                <div>
                  <strong>{position.product_name}</strong>
                  <small>{position.quantity_tender || 0} {position.unit_tender || ''} · {position.supplier_name || 'поставщик не указан'}</small>
                </div>
                <span>{formatMoney(position.total_cost_plan)}</span>
              </div>
            ))}
          </div>
        ) : (
          <div className="empty-state compact">Позиции не перенеслись из экономики.</div>
        )}
      </section>

      <details className="finance-entry-disclosure finance-subsection">
        <summary><Plus size={16} /> Добавить операцию</summary>
        <form className="finance-operation-form" onSubmit={onSubmitOperation}>
          <select
            value={operationDraft.operation_type}
            onChange={(event) => onDraftChange({ ...operationDraft, operation_type: event.target.value })}
          >
            {Object.entries(operationTypeLabels).map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </select>
          <select
            value={operationDraft.category}
            onChange={(event) => onDraftChange({ ...operationDraft, category: event.target.value })}
          >
            {Object.entries(categoryLabels).map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </select>
          <input
            inputMode="decimal"
            placeholder="План"
            value={operationDraft.amount_plan}
            onChange={(event) => onDraftChange({ ...operationDraft, amount_plan: event.target.value })}
          />
          <input
            inputMode="decimal"
            placeholder="Факт"
            value={operationDraft.amount_fact}
            onChange={(event) => onDraftChange({ ...operationDraft, amount_fact: event.target.value })}
          />
          <label className="finance-form-field">
            <span>Дата по плану</span>
            <input
              type="date"
              value={operationDraft.operation_date_plan}
              onChange={(event) => onDraftChange({ ...operationDraft, operation_date_plan: event.target.value })}
            />
          </label>
          <label className="finance-form-field">
            <span>Дата оплаты</span>
            <input
              type="date"
              value={operationDraft.operation_date_fact}
              onChange={(event) => onDraftChange({ ...operationDraft, operation_date_fact: event.target.value })}
            />
          </label>
          <input
            placeholder="Контрагент"
            value={operationDraft.counterparty}
            onChange={(event) => onDraftChange({ ...operationDraft, counterparty: event.target.value })}
          />
          <input
            placeholder="Комментарий"
            value={operationDraft.comment}
            onChange={(event) => onDraftChange({ ...operationDraft, comment: event.target.value })}
          />
          <button disabled={saving} type="submit"><Plus size={16} /> Добавить</button>
        </form>
      </details>

      <section className="finance-subsection">
        <h4>Операции</h4>
        <div className="finance-operation-list">
          {operations.length ? operations.map((operation) => (
            <div className="finance-operation-row" key={operation.id}>
              <div>
                <strong>{operationTypeLabels[operation.operation_type] || operation.operation_type} · {categoryLabels[operation.category] || operation.category}</strong>
                <small>
                  {operation.counterparty || 'контрагент не указан'}
                  {' · '}{formatFinanceDate(financeOperationDisplayDate(operation, deal))}
                  {' · '}{operation.comment || 'без комментария'}
                </small>
              </div>
              <span>{formatMoney(operation.amount_fact || operation.amount_plan)}</span>
              <button className="icon-button small" disabled={saving} onClick={() => onRemoveOperation(operation.id)} title="Удалить операцию" type="button">
                <Trash2 size={14} />
              </button>
            </div>
          )) : <div className="empty-state compact">Добавьте фактические расходы и доходы, чтобы увидеть прибыль.</div>}
        </div>
      </section>
    </div>
  )
}

function FinanceMini({ label, value }) {
  return (
    <div>
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  )
}

function FinanceOverviewTab({ deals, summary, upcomingPayments }) {
  const incoming = upcomingPayments.filter((payment) => payment.direction === 'income')
  const outgoing = upcomingPayments.filter((payment) => payment.direction === 'expense')
  const overdue = upcomingPayments.filter((payment) => payment.overdue)
  const waitingPayment = deals.filter((deal) => ['accepted', 'waiting_payment'].includes(deal.finance_status))
  const activeDeals = deals.filter((deal) => !['paid', 'closed', 'cancelled'].includes(deal.finance_status))
  const withoutPaymentDate = activeDeals.filter((deal) => (
    Number(deal.calculated_summary?.receivables || 0) > 0 && !deal.payment_due_at
  ))
  return (
    <div className="finance-overview-grid">
      <section className="finance-panel finance-calendar-panel">
        <div className="finance-panel-header">
          <div>
            <h3><CalendarDays size={18} /> Ближайшие деньги</h3>
            <p>Плановые поступления и платежи с указанной датой.</p>
          </div>
          <div className="finance-calendar-totals">
            <span className="income">+ {formatMoney(sumPayments(incoming))}</span>
            <span className="expense">− {formatMoney(sumPayments(outgoing))}</span>
          </div>
        </div>
        <div className="finance-payment-list">
          {upcomingPayments.length ? upcomingPayments.slice(0, 8).map((payment) => {
            const Icon = payment.direction === 'income' ? ArrowDownLeft : ArrowUpRight
            return (
              <div className={`finance-payment-row ${payment.direction} ${payment.overdue ? 'overdue' : ''}`} key={payment.id}>
                <div className="finance-payment-date">
                  <Icon size={16} />
                  <span>{formatFinanceDate(payment.date)}</span>
                </div>
                <div>
                  <strong>{payment.title}</strong>
                  <small>{payment.context}</small>
                </div>
                <strong>{payment.direction === 'income' ? '+' : '−'} {formatMoney(payment.amount)}</strong>
              </div>
            )
          }) : (
            <div className="empty-state compact">Плановых операций с датой пока нет.</div>
          )}
        </div>
      </section>

      <section className="finance-panel finance-control-panel">
        <h3>Контроль сделок</h3>
        <div className="finance-control-list">
          <FinanceControlRow label="Активные сделки" value={activeDeals.length} />
          <FinanceControlRow label="Ждем оплату" value={waitingPayment.length} tone={waitingPayment.length ? 'warning' : ''} />
          <FinanceControlRow label="Просроченные операции" value={overdue.length} tone={overdue.length ? 'danger' : ''} />
          <FinanceControlRow label="Без даты оплаты" value={withoutPaymentDate.length} tone={withoutPaymentDate.length ? 'warning' : ''} />
          <FinanceControlRow label="Убыточные сделки" value={summary?.loss_deals_count || 0} tone={summary?.loss_deals_count ? 'danger' : ''} />
        </div>
      </section>

      <FinanceSummaryTab summary={summary} />
    </div>
  )
}

function FinanceControlRow({ label, value, tone = '' }) {
  return (
    <div className={`finance-control-row ${tone}`}>
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  )
}

function FinanceMoneyTab({ deals, draft, operations, saving, onDraftChange, onRemoveOperation, onSubmit }) {
  const [filter, setFilter] = useState('all')
  const dealById = useMemo(() => new Map(deals.map((deal) => [Number(deal.id), deal])), [deals])
  const visibleOperations = operations.filter((operation) => {
    if (filter === 'income') return operation.operation_type === 'income'
    if (filter === 'expense') return operation.operation_type !== 'income'
    if (filter === 'general') return operation.operation_scope === 'general' || !operation.deal_id
    return true
  })
  const overheadCategories = Object.entries(categoryLabels).filter(([value]) => (
    [
      'tender_killer_development',
      'bank_service',
      'accounting',
      'electronic_signature',
      'server',
      'domain',
      'communications',
      'software',
      'legal',
      'advertising',
      'office',
      'tax_usn',
      'insurance_contribution',
      'other_overhead',
    ].includes(value)
  ))

  return (
    <section className="finance-panel">
      <div className="finance-panel-header">
        <div>
          <h3>Деньги</h3>
          <p>Все поступления и расходы в одном журнале.</p>
        </div>
        <div className="finance-segmented" aria-label="Фильтр операций">
          {[
            ['all', 'Все'],
            ['income', 'Поступления'],
            ['expense', 'Расходы'],
            ['general', 'Общие'],
          ].map(([value, label]) => (
            <button className={filter === value ? 'active' : ''} key={value} onClick={() => setFilter(value)} type="button">
              {label}
            </button>
          ))}
        </div>
      </div>

      <details className="finance-entry-disclosure">
        <summary><Plus size={16} /> Добавить общий расход или налог</summary>
        <form className="finance-operation-form wide" onSubmit={onSubmit}>
          <label className="finance-form-field">
            <span>Тип</span>
            <select
              value={draft.operation_type}
              onChange={(event) => onDraftChange({ ...draft, operation_type: event.target.value })}
            >
              <option value="expense">Расход</option>
              <option value="fee">Комиссия</option>
              <option value="tax">Налог</option>
              <option value="adjustment">Корректировка</option>
            </select>
          </label>
          <label className="finance-form-field">
            <span>Категория</span>
            <select
              value={draft.category}
              onChange={(event) => onDraftChange({ ...draft, category: event.target.value })}
            >
              {overheadCategories.map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
          </label>
          <label className="finance-form-field">
            <span>План, ₽</span>
            <input
              inputMode="decimal"
              value={draft.amount_plan}
              onChange={(event) => onDraftChange({ ...draft, amount_plan: event.target.value })}
            />
          </label>
          <label className="finance-form-field">
            <span>Факт, ₽</span>
            <input
              inputMode="decimal"
              value={draft.amount_fact}
              onChange={(event) => onDraftChange({ ...draft, amount_fact: event.target.value })}
            />
          </label>
          <label className="finance-form-field">
            <span>Дата по плану</span>
            <input
              type="date"
              value={draft.operation_date_plan}
              onChange={(event) => onDraftChange({ ...draft, operation_date_plan: event.target.value })}
            />
          </label>
          <label className="finance-form-field">
            <span>Дата оплаты</span>
            <input
              type="date"
              value={draft.operation_date_fact}
              onChange={(event) => onDraftChange({ ...draft, operation_date_fact: event.target.value })}
            />
          </label>
          <label className="finance-form-field">
            <span>Контрагент</span>
            <input
              value={draft.counterparty}
              onChange={(event) => onDraftChange({ ...draft, counterparty: event.target.value })}
            />
          </label>
          <label className="finance-form-field">
            <span>Комментарий</span>
            <input
              value={draft.comment}
              onChange={(event) => onDraftChange({ ...draft, comment: event.target.value })}
            />
          </label>
          <button disabled={saving} type="submit"><Plus size={16} /> Добавить</button>
        </form>
      </details>

      <div className="finance-operation-list wide finance-money-list">
        {visibleOperations.length ? visibleOperations.map((operation) => {
          const deal = dealById.get(Number(operation.deal_id))
          const isIncome = ['income', 'contribution'].includes(operation.operation_type)
          const Icon = isIncome ? ArrowDownLeft : ArrowUpRight
          const date = financeOperationDisplayDate(operation, deal)
          return (
            <div className={`finance-operation-row ${isIncome ? 'income' : 'expense'}`} key={operation.id}>
              <div>
                <strong><Icon size={15} /> {categoryLabels[operation.category] || operation.category}</strong>
                <small>
                  {deal?.deal_code || (operation.deal_id ? `Сделка #${operation.deal_id}` : 'Компания')}
                  {' · '}{operation.counterparty || 'контрагент не указан'}
                  {date ? ` · ${formatFinanceDate(date)}` : ' · дата не указана'}
                </small>
              </div>
              <span className="finance-operation-amount">
                {isIncome ? '+' : '−'} {formatMoney(operation.amount_fact || operation.amount_plan)}
                <small>{operation.amount_fact ? 'факт' : 'план'}</small>
              </span>
              <button className="icon-button small" disabled={saving} onClick={() => onRemoveOperation(operation.id)} title="Удалить операцию" type="button">
                <Trash2 size={14} />
              </button>
            </div>
          )
        }) : <div className="empty-state compact">Операций с таким фильтром пока нет.</div>}
      </div>
    </section>
  )
}

function FinanceCompanyTab({
  activeSection,
  exportUrl,
  partnerDraft,
  partnerOperationDraft,
  partnersPayload,
  saving,
  summary,
  taxDraft,
  taxSettings,
  onPartnerDraftChange,
  onPartnerOperationDraftChange,
  onSectionChange,
  onSubmitPartner,
  onSubmitPartnerOperation,
  onSubmitTaxSettings,
  onTaxDraftChange,
}) {
  return (
    <div className="finance-company-workspace">
      <div className="finance-subtabs" role="tablist" aria-label="Раздел компании">
        {[
          ['taxes', 'Налоги'],
          ['partners', 'Партнеры'],
          ['reports', 'Отчеты и Excel'],
        ].map(([value, label]) => (
          <button
            className={activeSection === value ? 'active' : ''}
            key={value}
            onClick={() => onSectionChange(value)}
            type="button"
          >
            {label}
          </button>
        ))}
      </div>

      {activeSection === 'taxes' && (
        <FinanceTaxesTab
          saving={saving}
          summary={summary}
          taxDraft={taxDraft}
          taxSettings={taxSettings}
          onSubmitTaxSettings={onSubmitTaxSettings}
          onTaxDraftChange={onTaxDraftChange}
        />
      )}
      {activeSection === 'partners' && (
        <FinancePartnersTab
          partnerDraft={partnerDraft}
          partnerOperationDraft={partnerOperationDraft}
          partnersPayload={partnersPayload}
          saving={saving}
          onPartnerDraftChange={onPartnerDraftChange}
          onPartnerOperationDraftChange={onPartnerOperationDraftChange}
          onSubmitPartner={onSubmitPartner}
          onSubmitPartnerOperation={onSubmitPartnerOperation}
        />
      )}
      {activeSection === 'reports' && (
        <div className="finance-company-reports">
          <FinanceSummaryTab summary={summary} />
          <FinanceExcelTab exportUrl={exportUrl} />
        </div>
      )}
    </div>
  )
}

function FinancePartnersTab({
  partnerDraft,
  partnerOperationDraft,
  partnersPayload,
  saving,
  onPartnerDraftChange,
  onPartnerOperationDraftChange,
  onSubmitPartner,
  onSubmitPartnerOperation,
}) {
  const partners = partnersPayload?.partners || []
  const totals = partnersPayload?.totals || {}
  return (
    <section className="finance-panel">
      <div className="finance-panel-header">
        <div>
          <h3>Партнеры и капитал</h3>
          <p>Вложения партнеров не считаются выручкой, а выводы не считаются расходами сделки.</p>
        </div>
        <strong>{formatMoney(totals.balance || 0)}</strong>
      </div>

      <div className="finance-partner-grid">
        {partners.map((partner) => (
          <article className="finance-partner-card" key={partner.id}>
            <div>
              <h4>{partner.name}</h4>
              <span>{partner.share_percent || 0}%</span>
            </div>
            <FinanceMini label="Баланс" value={formatMoney(partner.totals?.balance)} />
            <FinanceMini label="Вложения" value={formatMoney(partner.totals?.contributions)} />
            <FinanceMini label="Вывод" value={formatMoney(partner.totals?.withdrawals)} />
          </article>
        ))}
      </div>

      <form className="finance-inline-form" onSubmit={onSubmitPartner}>
        <input
          placeholder="Имя партнера"
          value={partnerDraft.name}
          onChange={(event) => onPartnerDraftChange({ ...partnerDraft, name: event.target.value })}
        />
        <input
          inputMode="decimal"
          placeholder="Доля, %"
          value={partnerDraft.share_percent}
          onChange={(event) => onPartnerDraftChange({ ...partnerDraft, share_percent: event.target.value })}
        />
        <button disabled={saving} type="submit"><Plus size={16} /> Добавить партнера</button>
      </form>

      <form className="finance-operation-form wide" onSubmit={onSubmitPartnerOperation}>
        <select
          value={partnerOperationDraft.partner_id}
          onChange={(event) => onPartnerOperationDraftChange({ ...partnerOperationDraft, partner_id: event.target.value })}
        >
          {partners.map((partner) => (
            <option key={partner.id} value={partner.id}>{partner.name}</option>
          ))}
        </select>
        <select
          value={partnerOperationDraft.operation_type}
          onChange={(event) => onPartnerOperationDraftChange({ ...partnerOperationDraft, operation_type: event.target.value })}
        >
          {Object.entries(partnerOperationLabels).map(([value, label]) => (
            <option key={value} value={value}>{label}</option>
          ))}
        </select>
        <input
          inputMode="decimal"
          placeholder="Сумма"
          value={partnerOperationDraft.amount}
          onChange={(event) => onPartnerOperationDraftChange({ ...partnerOperationDraft, amount: event.target.value })}
        />
        <input
          type="date"
          value={partnerOperationDraft.operation_date}
          onChange={(event) => onPartnerOperationDraftChange({ ...partnerOperationDraft, operation_date: event.target.value })}
        />
        <input
          placeholder="Комментарий"
          value={partnerOperationDraft.comment}
          onChange={(event) => onPartnerOperationDraftChange({ ...partnerOperationDraft, comment: event.target.value })}
        />
        <button disabled={saving || !partners.length} type="submit"><Plus size={16} /> Добавить операцию</button>
      </form>

      <div className="finance-operation-list wide">
        {partners.flatMap((partner) => (partner.operations || []).map((operation) => (
          <div className="finance-operation-row" key={operation.id}>
            <div>
              <strong>{partner.name} · {partnerOperationLabels[operation.operation_type] || operation.operation_type}</strong>
              <small>{formatFinanceDate(operation.operation_date)} · {operation.comment || 'без комментария'}</small>
            </div>
            <span>{formatMoney(operation.amount)}</span>
          </div>
        )))}
      </div>
    </section>
  )
}

function FinanceTaxesTab({ saving, summary, taxDraft, taxSettings, onSubmitTaxSettings, onTaxDraftChange }) {
  return (
    <section className="finance-panel">
      <h3>Налоги</h3>
      <div className="finance-mini-grid">
        <FinanceMini label="Доход оплаченный" value={formatMoney(summary?.revenue_paid)} />
        <FinanceMini label="Доход ожидаемый" value={formatMoney(summary?.revenue_expected)} />
        <FinanceMini label="УСН резерв" value={formatMoney(summary?.tax_reserve_expected)} />
        <FinanceMini label="УСН к уплате" value={formatMoney(summary?.tax_due_by_cash_income)} />
        <FinanceMini label="Налог оплачен" value={formatMoney(summary?.actual_tax_paid)} />
        <FinanceMini
          label="Отклонение"
          value={formatMoney((summary?.tax_due_by_cash_income || 0) - (summary?.actual_tax_paid || 0))}
        />
        <FinanceMini label="Взносы" value={formatMoney(summary?.estimated_contributions)} />
      </div>
      <div className="finance-note">
        Налог УСН считается по фактическому поступлению денег. Это управленческий расчет: он помогает держать резерв, но не заменяет бухгалтера и декларацию.
      </div>
      <form className="finance-operation-form wide" onSubmit={onSubmitTaxSettings}>
        <input
          inputMode="decimal"
          placeholder="УСН, %"
          value={taxDraft.usn_rate_percent ?? ''}
          onChange={(event) => onTaxDraftChange({ ...taxDraft, usn_rate_percent: event.target.value })}
        />
        <input
          inputMode="decimal"
          placeholder="Фиксированные взносы"
          value={taxDraft.fixed_contribution_amount ?? ''}
          onChange={(event) => onTaxDraftChange({ ...taxDraft, fixed_contribution_amount: event.target.value })}
        />
        <input
          inputMode="decimal"
          placeholder="Порог доп. взноса"
          value={taxDraft.additional_contribution_threshold ?? ''}
          onChange={(event) => onTaxDraftChange({ ...taxDraft, additional_contribution_threshold: event.target.value })}
        />
        <input
          inputMode="decimal"
          placeholder="Доп. взнос, %"
          value={taxDraft.additional_contribution_rate_percent ?? ''}
          onChange={(event) => onTaxDraftChange({ ...taxDraft, additional_contribution_rate_percent: event.target.value })}
        />
        <button disabled={saving} type="submit">Сохранить настройки {taxSettings?.year || new Date().getFullYear()}</button>
      </form>
    </section>
  )
}

function FinanceSummaryTab({ summary }) {
  const months = summary?.by_month || []
  const categories = summary?.by_category || []
  return (
    <section className="finance-panel">
      <h3>Сводка</h3>
      <div className="finance-bars">
        {months.map((month) => (
          <FinanceBar
            key={month.period}
            label={month.period}
            value={month.net_profit_expected}
            max={Math.max(...months.map((item) => Math.abs(Number(item.net_profit_expected) || 0)), 1)}
          />
        ))}
      </div>
      <h4>Расходы по категориям</h4>
      <div className="finance-bars">
        {categories.map((category) => (
          <FinanceBar
            key={category.category}
            label={categoryLabels[category.category] || category.category}
            value={category.fact || category.plan}
            max={Math.max(...categories.map((item) => Math.abs(Number(item.fact || item.plan) || 0)), 1)}
          />
        ))}
      </div>
    </section>
  )
}

function FinanceBar({ label, value, max }) {
  const width = `${Math.min(100, Math.round((Math.abs(Number(value) || 0) / max) * 100))}%`
  return (
    <div className="finance-bar-row">
      <span>{label}</span>
      <div><i style={{ width }} /></div>
      <strong>{formatMoney(value || 0)}</strong>
    </div>
  )
}

function FinanceExcelTab({ exportUrl }) {
  return (
    <section className="finance-panel">
      <h3>Excel</h3>
      <div className="finance-excel-actions">
        <a className="secondary-button" href={financeTemplateUrl()}>
          <FileSpreadsheet size={16} /> Скачать пустой шаблон
        </a>
        <a className="primary-action" href={exportUrl}>
          <Download size={16} /> Скачать заполненный отчет
        </a>
      </div>
      <p>Шаблон и отчет скачиваются даже если сделок пока нет.</p>
    </section>
  )
}

function buildUpcomingPayments(operations, deals) {
  const dealById = new Map(deals.map((deal) => [Number(deal.id), deal]))
  const today = todayIsoDate()
  return operations
    .map((operation) => {
      const deal = dealById.get(Number(operation.deal_id))
      const generatedContractIncome = isGeneratedContractIncome(operation)
      const dateSource = generatedContractIncome && deal
        ? deal.payment_due_at
        : operation.operation_date_plan
      const date = String(dateSource || '').slice(0, 10)
      const planned = Number(operation.amount_plan || 0)
      const paid = Number(operation.amount_fact || 0)
      const amount = Math.max(0, planned - paid)
      if (!date || !amount || operation.payment_status === 'paid') return null
      return {
        id: `operation-${operation.id}`,
        amount,
        date,
        direction: ['income', 'contribution'].includes(operation.operation_type) ? 'income' : 'expense',
        overdue: date < today,
        title: categoryLabels[operation.category] || operation.category || 'Операция',
        context: deal
          ? `${deal.deal_code || `Сделка #${deal.id}`} · ${deal.title || 'Без названия'}`
          : operation.deal_id ? `Сделка #${operation.deal_id}` : 'Компания',
      }
    })
    .filter(Boolean)
    .sort((left, right) => left.date.localeCompare(right.date) || left.id.localeCompare(right.id))
}

function isGeneratedContractIncome(operation) {
  return (
    operation.category === 'contract_payment'
    && String(operation.comment || '').includes('из снимка экономики')
  )
}

function financeOperationDisplayDate(operation, deal) {
  if (isGeneratedContractIncome(operation)) return deal?.payment_due_at || ''
  return operation.operation_date_fact || operation.operation_date_plan || ''
}

function sumPayments(payments) {
  return payments.reduce((total, payment) => total + Number(payment.amount || 0), 0)
}

function calculateDealMargin(summary) {
  const revenue = Number(summary.revenue_confirmed_or_expected || 0)
  if (!revenue) return null
  return (Number(summary.net_profit_expected || 0) / revenue) * 100
}

function formatPercent(value) {
  if (value == null || Number.isNaN(Number(value))) return 'маржа не рассчитана'
  return `маржа ${Number(value).toLocaleString('ru-RU', { maximumFractionDigits: 1 })}%`
}

function dealNextAction(deal) {
  const actions = {
    created: 'Зафиксировать контракт',
    contract_signed: 'Закупить товар',
    purchased: 'Отметить поставку',
    supplied: 'Подписать приемку',
    paid: 'Закрыть сделку',
    closed: 'Завершено',
    loss: 'Проверить убыток',
    cancelled: 'Отменена',
  }
  if (['accepted', 'waiting_payment'].includes(deal.finance_status)) {
    return deal.payment_due_at ? `Получить оплату до ${formatFinanceDate(deal.payment_due_at)}` : 'Указать дату оплаты'
  }
  return actions[deal.finance_status] || 'Проверить сделку'
}

function formatFinanceDate(value) {
  if (!value) return 'не указана'
  const date = new Date(String(value).slice(0, 10) + 'T00:00:00')
  if (Number.isNaN(date.getTime())) return String(value)
  return new Intl.DateTimeFormat('ru-RU', { day: '2-digit', month: '2-digit', year: 'numeric' }).format(date)
}

function buildPeriodParams(period) {
  const params = new URLSearchParams()
  if (period === 'all') return params
  const now = new Date()
  const start = new Date(now)
  if (period === 'month') start.setMonth(now.getMonth() - 1)
  if (period === 'quarter') start.setMonth(now.getMonth() - 3)
  if (period === 'halfyear') start.setMonth(now.getMonth() - 6)
  if (period === 'year') start.setFullYear(now.getFullYear() - 1)
  params.set('period_start', start.toISOString().slice(0, 10))
  params.set('period_end', now.toISOString().slice(0, 10))
  return params
}

function todayIsoDate() {
  return new Date().toISOString().slice(0, 10)
}
