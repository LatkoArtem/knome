import { useEffect, useRef, useState } from 'react'

/* Steps that people count in: hours for minutes, round numbers for the rest */
const STEPS = { time: [15, 30, 60, 120, 180, 240, 480, 720], plain: [1, 2, 5, 10, 20, 50, 100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000, 20000, 25000, 50000, 100000] }
export const stepFor = (max, time) => { const steps = time ? STEPS.time : STEPS.plain; return steps.find((step) => max / step <= 3) ?? Math.ceil(max / 3) }

/* One very high bar, like the rent, would press all the others to the floor. It is cut and marked, its number stands above it */
export function ceiling(values) {
  const [first = 0, second = 0] = [...values].sort((a, b) => b - a)
  return second > 0 && first > second * 2.5 ? { top: second * 1.3, cut: true } : { top: first, cut: false }
}

/* Bars or a line, one point a day.
   points: { value, light, pale } where null is a gap, `light` is the pale lower part of a bar and a `pale` day is not over yet.
   say(i): a point in words for the keyboard and a screen reader. tick(i): the text under it. axis(value): the text of a line.
   mini: no axes and no choice, the last bar is today */
export default function Chart({ points, line, mini, height = 220, max, label, say, tick, axis, time, short, picked = null, onPick, average }) {
  const box = useRef(null)
  const [width, setWidth] = useState(0)
  useEffect(() => {
    const observer = new ResizeObserver(([{ contentRect }]) => setWidth(contentRect.width))
    observer.observe(box.current)
    return () => observer.disconnect()
  }, [])

  const values = points.map((p) => p.value ?? 0)
  const { top, cut } = line ? { top: max, cut: false } : ceiling(values)
  const step = mini ? 0 : line ? max / 2 : stepFor(Math.max(top, 1), time)
  const scale = mini ? Math.max(max ?? top, 1) : line ? max : Math.max(Math.ceil((cut ? top / 1.3 : top) / step) * step * (cut ? 1.2 : 1), step)
  const lines = mini ? [] : Array.from({ length: Math.floor(scale / step + 0.001) + 1 }, (_, i) => i * step)

  const right = mini ? 0 : Math.max(44, ...lines.map((value) => String(axis(value)).length * 6.2 + 8)) // room for the longest text of the axis
  const head = mini ? 2 : 22
  const floor = height - (mini ? 1 : 24)
  const plot = Math.max(width - right, 0)
  const slot = plot / points.length
  const bar = Math.max(Math.min(slot * (mini ? 0.62 : 0.66), mini ? 14 : 26), 2)
  const x = (i) => slot * (i + 0.5)
  const y = (value) => floor - (Math.min(value, scale) / scale) * (floor - head)
  const radius = Math.min(bar / 2, mini ? 3 : 5)
  const known = points.map((p, i) => [i, p.value]).filter(([, value]) => value !== null)
  const last = points.length - 1

  const at = (e) => Math.min(Math.max(Math.floor((e.clientX - box.current.getBoundingClientRect().left) / slot), 0), last)
  const keys = { ArrowLeft: -1, ArrowRight: 1, Home: -Infinity, End: Infinity }
  const choose = onPick && {
    tabIndex: 0, role: 'slider', 'aria-valuemin': 1, 'aria-valuemax': points.length, 'aria-valuenow': (picked ?? last) + 1, 'aria-valuetext': say(picked ?? last),
    onPointerMove: (e) => { if (e.pointerType === 'mouse' || e.buttons) onPick(at(e)) },
    onPointerDown: (e) => onPick(e.pointerType !== 'mouse' && picked === at(e) ? null : at(e)),
    onPointerLeave: (e) => { if (e.pointerType === 'mouse') onPick(null) },
    onBlur: () => onPick(null),
    onKeyDown: (e) => {
      if (e.key === 'Escape') onPick(null)
      if (!(e.key in keys)) return
      e.preventDefault()
      onPick(Math.min(Math.max((picked ?? (keys[e.key] > 0 ? -1 : last + 1)) + keys[e.key], 0), last))
    },
  }

  return (
    <div ref={box} {...(choose ?? { role: mini ? undefined : 'img', 'aria-hidden': mini || undefined })} aria-label={mini ? undefined : label}
      className={`relative select-none ${choose ? 'touch-pan-y cursor-crosshair rounded-lg' : ''}`} style={{ height }}>
      {width > 0 && (
        <svg width={width} height={height} aria-hidden="true" className="absolute inset-0 block overflow-visible">
          {lines.map((value) => (
            <g key={value}>
              <line x1={0} x2={plot} y1={y(value)} y2={y(value)} stroke="var(--line)" strokeWidth={value ? 0.75 : 1} />
              <text x={width} y={y(value) + 4} textAnchor="end" className="fill-dim text-[12px] tabular-nums">{axis(value)}</text>
            </g>
          ))}
          {average > 0 && <line x1={0} x2={plot} y1={y(average)} y2={y(average)} stroke="var(--mark)" strokeWidth={1.5} strokeDasharray="1 5" strokeLinecap="round" />}
          {picked !== null && <line x1={x(picked)} x2={x(picked)} y1={2} y2={floor} stroke="var(--line)" strokeWidth={1.5} />}

          {line ? (
            <>
              <polyline points={known.map(([i, value]) => `${x(i)},${y(value)}`).join(' ')} fill="none" stroke="var(--mark)" strokeWidth={mini ? 2 : 2.5} strokeLinecap="round" strokeLinejoin="round" />
              {known.filter(([i], n) => (points.length <= 14 && !mini) || n === known.length - 1 || i === picked).map(([i, value]) => (
                <circle key={i} cx={x(i)} cy={y(value)} r={mini ? 3.5 : i === picked ? 6.5 : 5} fill="var(--mark)" stroke="var(--card)" strokeWidth={2} />
              ))}
            </>
          ) : (
            <svg x={0} y={0} width={plot} height={floor}>
              {points.map(({ value, light = 0, pale }, i) => {
                const strength = mini ? (i === last ? 1 : 0.42) : picked === i || (picked === null && !pale) ? 1 : 0.35
                const from = value ? Math.min(y(value), floor - 3) : floor - 3
                return (
                  <g key={i} opacity={value ? strength : 1} style={{ transition: 'opacity .15s' }}>
                    <rect x={x(i) - bar / 2} width={bar} rx={radius} fill={value ? 'var(--mark)' : 'var(--fill)'}
                      style={{ y: from, height: floor - from + radius, transition: 'y .6s cubic-bezier(.2,.8,.2,1), height .6s cubic-bezier(.2,.8,.2,1)' }} />
                    {light > 0 && <rect x={x(i) - bar / 2} width={bar} rx={light < value ? 0 : radius} fill="color-mix(in srgb, var(--mark) 38%, var(--card))" style={{ y: y(light), height: floor - y(light) + (light < value ? 0 : radius) }} />}
                    {light > 0 && light < value && <rect x={x(i) - bar / 2} width={bar} y={y(light) - 1} height={2} fill="var(--card)" />}
                    {cut && value > scale && <path d={`M${x(i) - bar / 2 - 1} ${head + 13}l${bar + 2} -5`} stroke="var(--card)" strokeWidth={mini ? 2 : 3} />}
                  </g>
                )
              })}
            </svg>
          )}
          {!mini && cut && values.map((value, i) => value > scale && (
            <text key={i} x={Math.min(Math.max(x(i), 22), plot - 22)} y={head - 7} textAnchor="middle" className="fill-ink text-[12px] font-semibold tabular-nums">{short(value)}</text>
          ))}
          {!mini && points.map((_, i) => tick(i) && (
            <text key={i} x={Math.max(x(i), tick(i).length * 3.4)} y={height - 5} textAnchor="middle" className="fill-dim text-[12px]">{tick(i)}</text>
          ))}
        </svg>
      )}
    </div>
  )
}
