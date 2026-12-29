export default function Logo({ className = '' }) {
  return (
    <span className={`inline-flex items-center gap-2.5 font-semibold text-zinc-100 ${className}`}>
      <img src={`${import.meta.env.BASE_URL}favicon.svg`} alt="" className="w-7 h-7" />
      Knome
    </span>
  )
}
