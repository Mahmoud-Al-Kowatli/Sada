import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { useRead } from '@/shared/api/queries'
import { useAdmin } from './useAdmin'
function download(text: string, format: 'csv' | 'json') {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(
    new Blob([text], { type: format === 'csv' ? 'text/csv;charset=utf-8' : 'application/json' }),
  )
  a.download = 'sada-models.' + format
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
function csvCell(v: string) {
  const safe = /^\s*[=+@-]/.test(v) ? "'" + v : v
  return '"' + safe.replace(/"/g, '""') + '"'
}
export function Reports() {
  useTranslation()

  const { data, notice } = useAdmin(useRead('/admin/model-reports', {}, {}))
  if (!data?.length)
    return (
      <div className="card">
        {notice}
        {data && tr('No valid evaluation reports have been published yet.')}
      </div>
    )
  const rows = data.flatMap((m) => m.conditions.map((c) => ({ ...c, model: m.model_version })))
  const csv = [
    'model,condition,eer,auc,tn,fp,fn,tp',
    ...rows.map((r) =>
      [csvCell(r.model), csvCell(r.condition), r.eer, r.auc, ...r.confusion_matrix.flat()].join(','),
    ),
  ].join('\r\n')
  return (
    <div className="card">
      {notice}
      <p>{tr('Published evaluation results. Each matrix shows the sample count per class.')}</p>
      <table>
        <thead>
          <tr>
            <th>{tr('Model')}</th>
            <th>{tr('Channel')}</th>
            <th>EER</th>
            <th>AUC</th>
            <th>{tr('Confusion matrix')}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              <td>{r.model}</td>
              <td>{r.condition}</td>
              <td>{(r.eer * 100).toFixed(2)}%</td>
              <td>{r.auc.toFixed(4)}</td>
              <td dir="ltr">
                TN {r.confusion_matrix[0][0]} · FP {r.confusion_matrix[0][1]}
                <br />
                FN {r.confusion_matrix[1][0]} · TP {r.confusion_matrix[1][1]}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="actions">
        <button className="btn" onClick={() => download(csv, 'csv')}>
          {tr('Download CSV')}
        </button>
        <button className="btn secondary" onClick={() => download(JSON.stringify(data, null, 2), 'json')}>
          {tr('Download JSON')}
        </button>
      </div>
    </div>
  )
}
