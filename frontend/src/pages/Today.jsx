import Chat from '../components/Chat'
import { Panel, Strip } from '../components/Today'
import { useToday } from '../hooks/useToday'

/* The main screen: what is written on the left changes the numbers on the right */
export default function Today() {
  const today = useToday()
  return (
    <div className="flex flex-col lg:flex-row h-full">
      <Strip today={today} />
      <Chat />
      <aside className="hidden lg:block w-[22rem] xl:w-[26rem] shrink-0 border-l border-zinc-700 overflow-y-auto p-4">
        <Panel today={today} />
      </aside>
    </div>
  )
}
