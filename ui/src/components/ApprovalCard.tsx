import type { InterruptPayload } from '../lib/types'

interface Props {
  interrupt: InterruptPayload
  onDecide: (approved: boolean) => void
  disabled: boolean
}

export function ApprovalCard({ interrupt, onDecide, disabled }: Props) {
  return (
    <div className="rounded-xl border-2 border-amber-300 bg-amber-50 p-4 dark:border-amber-700 dark:bg-amber-950">
      <div className="flex items-center gap-2 text-sm font-semibold text-amber-800 dark:text-amber-300">
        <span aria-hidden>⏸</span> Approval needed before this action runs
      </div>
      <dl className="mt-2 space-y-1 text-sm text-amber-900 dark:text-amber-200">
        <div className="flex gap-2">
          <dt className="font-medium">Action:</dt>
          <dd className="font-mono">{interrupt.action}</dd>
        </div>
        <div className="flex gap-2">
          <dt className="font-medium">Details:</dt>
          <dd>{interrupt.details}</dd>
        </div>
      </dl>
      <div className="mt-3 flex gap-2">
        <button
          type="button"
          disabled={disabled}
          onClick={() => onDecide(true)}
          className="rounded-lg bg-emerald-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
        >
          Approve
        </button>
        <button
          type="button"
          disabled={disabled}
          onClick={() => onDecide(false)}
          className="rounded-lg bg-rose-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-rose-700 disabled:opacity-50"
        >
          Reject
        </button>
      </div>
    </div>
  )
}
