import { tr } from '@/locales'
export const requestLabels: Record<string, string> = {
  get RAISE_LIMIT() {
    return tr('Raise daily transfer limit')
  },
  get RELEASE_HELD() {
    return tr('Release a held transfer')
  },
  get UPDATE_CONTACT() {
    return tr('Update contact information')
  },
}
export const ruleLabels: Record<string, string> = {
  get MANUAL_REVIEW() {
    return tr('Support request review')
  },
  get LARGE_AMOUNT() {
    return tr('High amount')
  },
  get NEW_DESTINATION() {
    return tr('New recipient')
  },
  get REPEATED_ATTEMPTS() {
    return tr('Repeated attempts')
  },
  get AUDIO_HIGH_SUSPICION() {
    return tr('High audio suspicion')
  },
  get AUDIO_SUSPICION() {
    return tr('Audio suspicion')
  },
  get AUDIO_UNAVAILABLE() {
    return tr('Voice assessment unavailable')
  },
  get AUDIO_INSUFFICIENT_QUALITY() {
    return tr('Insufficient recording quality')
  },
  get AUDIO_INVALID_AUDIO() {
    return tr('Invalid audio file')
  },
  get SENSITIVE_REQUEST_TYPE() {
    return tr('Sensitive request')
  },
  get OPEN_CASE_EXISTS() {
    return tr('Existing open case')
  },
}
