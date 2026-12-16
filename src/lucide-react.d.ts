declare module 'lucide-react/icons/*' {
  import type { ComponentType, SVGProps } from 'react'

  const Icon: ComponentType<SVGProps<SVGSVGElement> & {
    size?: string | number
    color?: string
    strokeWidth?: number
    absoluteStrokeWidth?: boolean
  }>
  export default Icon
}
