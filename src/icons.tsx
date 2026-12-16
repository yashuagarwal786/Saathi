import type { ReactNode, SVGProps } from 'react'
import { createElement } from 'react'
export { default as ArrowDown } from 'lucide-react/icons/arrow-down'
export { default as ArrowDownLeft } from 'lucide-react/icons/arrow-down-left'
export { default as ArrowLeft } from 'lucide-react/icons/arrow-left'
export { default as ArrowRight } from 'lucide-react/icons/arrow-right'
export { default as ArrowUpRight } from 'lucide-react/icons/arrow-up-right'
export { default as BadgeCheck } from 'lucide-react/icons/badge-check'
export { default as Banknote } from 'lucide-react/icons/banknote'
export { default as BookOpen } from 'lucide-react/icons/book-open'
export { default as Check } from 'lucide-react/icons/check'
export { default as CheckCheck } from 'lucide-react/icons/check-check'
export { default as ChevronDown } from 'lucide-react/icons/chevron-down'
export { default as ChevronRight } from 'lucide-react/icons/chevron-right'
export { default as CircleHelp } from 'lucide-react/icons/circle-help'
export { default as ClipboardCheck } from 'lucide-react/icons/clipboard-check'
export { default as Clock3 } from 'lucide-react/icons/clock-3'
export { default as FileText } from 'lucide-react/icons/file-text'
export { default as Heart } from 'lucide-react/icons/heart'
export { default as Leaf } from 'lucide-react/icons/leaf'
export { default as LockKeyhole } from 'lucide-react/icons/lock-keyhole'
export { default as Menu } from 'lucide-react/icons/menu'
export { default as Moon } from 'lucide-react/icons/moon'
export { default as MessageCircle } from 'lucide-react/icons/message-circle'
export { default as Mic } from 'lucide-react/icons/mic'
export { default as Pause } from 'lucide-react/icons/pause'
export { default as Play } from 'lucide-react/icons/play'
export { default as RotateCcw } from 'lucide-react/icons/rotate-ccw'
export { default as Search } from 'lucide-react/icons/search'
export { default as ShieldCheck } from 'lucide-react/icons/badge-check'
export { default as Sparkles } from 'lucide-react/icons/image-sparkles'
export { default as Sprout } from 'lucide-react/icons/leaf'
export { default as Volume2 } from 'lucide-react/icons/audio-lines'

type MiniIconProps = SVGProps<SVGSVGElement> & { children: ReactNode; size?: number }
function MiniIcon({ children, size = 24, ...props }: MiniIconProps) {
  return createElement('svg', { xmlns: 'http://www.w3.org/2000/svg', width: size, height: size, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 2, strokeLinecap: 'round', strokeLinejoin: 'round', ...props }, children)
}
export function X(props: SVGProps<SVGSVGElement> & { size?: number }) { return <MiniIcon {...props}><path d="m18 6-12 12M6 6l12 12" /></MiniIcon> }
export function Send(props: SVGProps<SVGSVGElement> & { size?: number }) { return <MiniIcon {...props}><path d="m22 2-7 20-4-9-9-4Z" /><path d="M22 2 11 13" /></MiniIcon> }
export function Sun(props: SVGProps<SVGSVGElement> & { size?: number }) { return <MiniIcon {...props}><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42M2 12h2m16 0h2M4.93 19.07l1.42-1.42m11.3-11.3 1.42-1.42" /></MiniIcon> }
