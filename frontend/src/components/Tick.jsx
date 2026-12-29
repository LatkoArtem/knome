import { Check } from 'lucide-react'

/* A check box: the box is small, the button around it is big enough for a finger */
export default function Tick({ label, done = false, disabled = false, onClick }) {
  return (
    <button type="button" role="checkbox" aria-checked={done} aria-label={label} disabled={disabled} onClick={onClick}
      className="group/tick w-10 h-10 -my-2 -ml-2.5 shrink-0">
      <span className={`w-5 h-5 rounded-md border-2 flex items-center justify-center transition-colors ${
        done ? 'bg-blue-600 border-blue-600' : 'border-zinc-500 group-hover/tick:border-blue-400'
      }`}>
        {done && <Check className="w-3.5 h-3.5 text-white" strokeWidth={3} />}
      </span>
    </button>
  )
}
