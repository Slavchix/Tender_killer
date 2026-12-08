const LEGAL_METHOD_FALLBACKS = {
  small_purchase: {
    label: 'Малая закупка',
    short: 'Малая',
    tone: 'green',
    meaning: 'Быстрый сценарий малой закупки; проверь цену, условия и основание.',
  },
  sole_supplier_44fz: {
    label: 'Единственный поставщик',
    short: 'Ед. поставщик',
    tone: 'green',
    meaning: 'Похоже на закупку у единственного поставщика; проверь основание ст. 93.',
  },
  auction_44fz: {
    label: 'Аукцион 44-ФЗ',
    short: 'Аукцион',
    tone: 'warning',
    meaning: 'Полноценная конкурентная процедура 44-ФЗ, обычно с ценовой борьбой.',
  },
  contest_44fz: {
    label: 'Конкурс 44-ФЗ',
    short: 'Конкурс',
    tone: 'purple',
    meaning: 'Конкурентная процедура: смотри критерии оценки, опыт и качество.',
  },
  request_for_quotations_44fz: {
    label: 'Запрос котировок 44-ФЗ',
    short: 'Запрос котировок',
    tone: 'warning',
    meaning: 'Это запрос котировок 44-ФЗ, не котировочная сессия портала малых закупок.',
  },
  commercial_or_223fz: {
    label: '223-ФЗ / коммерческая',
    short: '223-ФЗ',
    tone: 'neutral',
    meaning: 'Нужно смотреть правила заказчика и площадки, 44-ФЗ логика может не подходить.',
  },
  unknown: {
    label: 'Тип не определен',
    short: 'Не определено',
    tone: 'unknown',
    meaning: 'Системе не хватило надежных признаков для классификации.',
  },
}

const PLATFORM_HINTS = {
  mini_auction: {
    label: 'Котировочная сессия',
    short: 'Котировка',
    tone: 'blue',
    meaning: 'Мини-торг на портале малых закупок, не полноценный аукцион 44-ФЗ.',
  },
  electronic_auction: {
    label: 'Аукцион 44-ФЗ',
    short: 'Аукцион',
    tone: 'warning',
  },
  offer_selection: {
    label: 'Подбор оферты',
    short: 'Оферта',
    tone: 'green',
  },
  catalog_purchase: {
    label: 'Электронный магазин',
    short: 'Эл-магазин',
    tone: 'green',
  },
  direct_offer: {
    label: 'Прямая оферта',
    short: 'Оферта',
    tone: 'green',
  },
  quote_request: {
    label: 'Запрос котировок',
    short: 'Котировки',
    tone: 'warning',
  },
}

const SOURCE_FALLBACKS = {
  mosreg: {
    label: 'Малая закупка МО',
    short: 'Малая МО',
    tone: 'green',
    meaning: 'Площадка МО обычно ведет малые закупки через электронный магазин; проверь цену и условия перед решением.',
  },
  mosreg_market: {
    label: 'Малая закупка МО',
    short: 'Малая МО',
    tone: 'green',
    meaning: 'Площадка МО обычно ведет малые закупки через электронный магазин; проверь цену и условия перед решением.',
  },
  moscow: {
    label: 'Малая закупка',
    short: 'Малая',
    tone: 'green',
    meaning: 'Портал поставщиков обычно ведет малые закупки; проверь, это котировочная сессия, оферта или магазин.',
  },
  moscow_supplier_portal: {
    label: 'Малая закупка',
    short: 'Малая',
    tone: 'green',
    meaning: 'Портал поставщиков обычно ведет малые закупки; проверь, это котировочная сессия, оферта или магазин.',
  },
}

export function procedureClassification(tender) {
  return tender?.procedure_classification && typeof tender.procedure_classification === 'object'
    ? tender.procedure_classification
    : {}
}

export function procedureBadgeLabel(tender) {
  const display = procedureDisplayParts(tender)
  return display.classificationLabel || display.storedLabel || display.platformHint?.label || display.legalFallback?.label || display.sourceFallback?.label || LEGAL_METHOD_FALLBACKS.unknown.label
}

export function procedureShortLabel(tender) {
  const display = procedureDisplayParts(tender)
  return display.classificationShort || display.platformHint?.short || display.legalFallback?.short || display.sourceFallback?.short || procedureBadgeLabel(tender)
}

export function procedureTone(tender) {
  const display = procedureDisplayParts(tender)
  return display.classificationTone || display.platformHint?.tone || display.legalFallback?.tone || display.sourceFallback?.tone || 'unknown'
}

export function procedureMeaning(tender) {
  const display = procedureDisplayParts(tender)
  return display.platformHint?.meaning || display.legalFallback?.meaning || display.sourceFallback?.meaning || LEGAL_METHOD_FALLBACKS.unknown.meaning
}

export function procedureEvidenceItems(tender, limit = 3) {
  const evidence = procedureClassification(tender).evidence
  return Array.isArray(evidence) ? evidence.filter((item) => item?.value).slice(0, limit) : []
}

export function procedureBadgeTitle(tender) {
  const classification = procedureClassification(tender)
  const confidence = classification.confidence || tender?.procedure_confidence
  const parts = [procedureMeaning(tender)]
  if (confidence) parts.push(`Уверенность: ${Math.round(Number(confidence) * 100)}%`)
  procedureEvidenceItems(tender, 2).forEach((item) => {
    parts.push(`${item.field}: ${item.value}`)
  })
  return parts.join('\n')
}

function procedureDisplayParts(tender) {
  const classification = procedureClassification(tender)
  const legalMethod = classification.legal_method || tender?.legal_method
  const platformHint = PLATFORM_HINTS[classification.platform_mechanism || tender?.platform_mechanism]
  const legalFallback = legalMethod && legalMethod !== 'unknown' ? LEGAL_METHOD_FALLBACKS[legalMethod] : null
  const sourceFallback = sourceProcedureFallback(tender)
  const classificationKnown = classification.legal_method && classification.legal_method !== 'unknown'

  return {
    classificationLabel: classificationKnown ? cleanKnownLabel(classification.display_label) : '',
    classificationShort: classificationKnown ? cleanKnownLabel(classification.short_label) : '',
    classificationTone: classificationKnown ? classification.tone : '',
    legalFallback,
    platformHint,
    sourceFallback,
    storedLabel: cleanKnownLabel(tender?.procedure_display_label),
  }
}

function cleanKnownLabel(value) {
  const label = String(value || '').trim()
  return label && label !== LEGAL_METHOD_FALLBACKS.unknown.label && label !== LEGAL_METHOD_FALLBACKS.unknown.short ? label : ''
}

function sourceProcedureFallback(tender) {
  const source = String(tender?.source_family || tender?.source || '').trim().toLowerCase()
  if (SOURCE_FALLBACKS[source]) return SOURCE_FALLBACKS[source]
  if (source.includes('mosreg')) return SOURCE_FALLBACKS.mosreg_market
  if (source.includes('moscow') || source.includes('zakupki_mos')) return SOURCE_FALLBACKS.moscow_supplier_portal

  const url = String(tender?.url || '').trim().toLowerCase()
  if (url.includes('market.mosreg.ru')) return SOURCE_FALLBACKS.mosreg_market
  if (url.includes('zakupki.mos.ru')) return SOURCE_FALLBACKS.moscow_supplier_portal
  return null
}
