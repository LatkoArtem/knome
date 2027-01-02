export default function Logo({ className = '' }) {
  return (
    <span className={`inline-flex items-center gap-2 text-lg font-bold tracking-tight ${className}`}>
      <img src={`${import.meta.env.BASE_URL}favicon.svg`} alt="" width="28" height="28" className="w-7 h-7" />Knome
    </span>
  )
}
