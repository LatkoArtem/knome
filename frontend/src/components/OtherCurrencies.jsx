/* Sums in different currencies are never added up: the smaller ones stand next to the main total */
export default function OtherCurrencies({ spending }) {
  return Object.entries(spending.other_currencies).map(([code, sum]) => (
    <span key={code} className="text-sm font-normal text-zinc-400 ml-2 whitespace-nowrap">+ {sum.toFixed(0)} {code}</span>
  ))
}
