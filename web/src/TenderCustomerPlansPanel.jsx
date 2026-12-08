import { CalendarDays, ExternalLink } from 'lucide-react'

export function TenderCustomerPlansPanel({ tender, defaultOpen = false }) {
  const plans = tender.customer_purchase_plans || {}
  const links = (plans.links || []).filter((link) => link?.url)
  const customerInn = plans.identity?.customer_inn || tender.customer_inn || ''

  if (!links.length) return null

  return (
    <details className="customer-plans-panel" data-customer-plans-panel open={defaultOpen}>
      <summary>
        <span><CalendarDays size={15} /> Планы заказчика в ЕИС</span>
        <strong>{customerInn ? `ИНН ${customerInn}` : 'ручная проверка'}</strong>
      </summary>
      <div className="customer-plans-body">
        <p>{plans.note || 'Официальный поиск ЕИС по планам-графикам заказчика.'}</p>
        <div className="customer-plans-links">
          {links.map((link) => (
            <a className="customer-plans-link" href={link.url} key={link.id || link.url} rel="noreferrer" target="_blank">
              {link.label || `Планы ${link.year || ''}`}
              <ExternalLink size={13} />
            </a>
          ))}
        </div>
      </div>
    </details>
  )
}
