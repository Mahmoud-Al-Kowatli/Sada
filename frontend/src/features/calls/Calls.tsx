import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { Failure } from '@/shared/components/Feedback'
import { useCall } from './useCall'
const messages = {
  get unknown() {
    return tr('Assessment unavailable')
  },
  get low() {
    return tr('Low risk')
  },
  get medium() {
    return tr('Medium risk')
  },
  get high() {
    return tr('High risk')
  },
}

export function Calls() {
  useTranslation()
  const {
    player,
    state,
    staff,
    customer,
    consent,
    setConsent,
    waiting,
    score,
    begin,
    error,
    disconnect,
    queue,
    config,
  } = useCall()
  return (
    <>
      <h1>{tr('Live support')}</h1>
      <p className="lead">
        {tr(
          'A live voice call with a support agent for demonstration. Keep passwords and verification codes private.',
        )}
      </p>
      <div className="card">
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        {config.error && <Failure error={config.error} retry={config.refetch} />}
        {!state && customer && config.data && (
          <>
            <label>
              <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />{' '}
              {tr(
                'I agree to share my voice with the agent and send microphone samples every four seconds for audio assessment during this call.',
              )}
            </label>
            <div className="actions">
              <button className="btn" disabled={!consent} onClick={() => begin()}>
                {tr('Call support')}
              </button>
            </div>
          </>
        )}
        {!state && staff && config.data && (
          <>
            <h3>{tr('Waiting calls')}</h3>
            {queue.error && <Failure error={queue.error} retry={queue.refetch} />}
            {!waiting.length && <p>{tr('No calls waiting')}</p>}
            {waiting.map((w) => (
              <div className="update" key={w.id}>
                {w.name}
                <button className="btn" onClick={() => begin(w.id)}>
                  {tr('Answer call')}
                </button>
              </div>
            ))}
          </>
        )}
        {state && (
          <>
            <h3 role="status">{state}</h3>
            {score && (
              <p
                role="status"
                className={
                  'chip ' +
                  { low: 'COMPLETED', medium: 'HELD', high: 'REJECTED', unknown: 'UNAVAILABLE' }[score.level]
                }
              >
                {messages[score.level]} · {score.value?.toFixed(2) ?? score.status} · {score.model}
              </p>
            )}
            <div className="actions">
              <button className="btn reject" onClick={disconnect}>
                {tr('End call')}
              </button>
            </div>
          </>
        )}
        <audio ref={player} autoPlay controls hidden={!state} />
      </div>
    </>
  )
}
