import Decimal from 'decimal.js'
import i18n from '@/locales'
export { digits } from './digits'
export function isMoney(value: string) {
  return /^\d{1,16}(\.\d{1,2})?$/.test(value) && new Decimal(value).gt(0)
}
export function remaining(limit: string, used: string) {
  return new Decimal(limit).minus(used).toFixed(2)
}
export const amountText = (value: string | number) => {
  const [integer, frac] = new Decimal(value).toFixed(2).split('.')
  return integer.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + '.' + frac
}
export function fmtMoney(value: string | number, currency = 'SAR') {
  return amountText(value) + ' ' + (i18n.language === 'ar' && currency === 'SAR' ? 'ر.س' : currency)
}
export const fmtDate = (iso: string | null | undefined) =>
  iso
    ? new Date(/(Z|[+-]\d{2}:\d{2})$/.test(iso) ? iso : iso + 'Z').toLocaleString(
        i18n.language === 'ar' ? 'ar-SA-u-ca-gregory-nu-latn' : 'en-GB',
        { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' },
      )
    : '—'
