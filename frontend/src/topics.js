import {
  BookOpen, Briefcase, Check, CreditCard, Dumbbell, Ellipsis, Gauge, Heart, House, Moon, NotebookPen, Plane, Scale, Settings, Target, Users, Wallet,
} from 'lucide-react'

/* The name of a topic is `nav.<topic>` in the texts, its colours are in index.css under [data-topic] */
export const TOPICS = {
  money: { to: '/finance', Icon: Wallet },
  health: { to: '/health', Icon: Heart },
  sleep: { to: '/sleep', Icon: Moon },
  learning: { to: '/learning', Icon: BookOpen },
  workout: { to: '/workout', Icon: Dumbbell },
  tasks: { to: '/productivity', Icon: Check },
  goals: { to: '/goals', Icon: Target },
  journal: { to: '/reflection', Icon: NotebookPen },
  contacts: { to: '/relationships', Icon: Users },
  career: { to: '/career', Icon: Briefcase },
  subscriptions: { to: '/subscriptions', Icon: CreditCard },
  networth: { to: '/net-worth', Icon: Scale },
  home: { to: '/home', Icon: House },
  trips: { to: '/trips', Icon: Plane },
  overview: { to: '/dashboard', Icon: Gauge },
  settings: { to: '/settings', Icon: Settings },
  more: { to: '/more', Icon: Ellipsis },
}
export const topicOf = (pathname) => Object.keys(TOPICS).find((topic) => TOPICS[topic].to === pathname)
