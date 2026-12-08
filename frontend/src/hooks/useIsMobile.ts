import { useEffect, useState } from 'react'

// 移动端断点判定（与各页面 CSS 的 768px 断点保持一致）
const DEFAULT_BREAKPOINT = 768

export function useIsMobile(breakpoint: number = DEFAULT_BREAKPOINT): boolean {
  const [isMobile, setIsMobile] = useState<boolean>(() =>
    typeof window !== 'undefined'
      ? window.matchMedia(`(max-width: ${breakpoint - 1}px)`).matches
      : false
  )

  useEffect(() => {
    const mq = window.matchMedia(`(max-width: ${breakpoint - 1}px)`)
    const onChange = (e: MediaQueryListEvent) => setIsMobile(e.matches)
    // 兼容旧版 Safari 的 addListener
    if (mq.addEventListener) {
      mq.addEventListener('change', onChange)
    } else {
      (mq as any).addListener(onChange)
    }
    setIsMobile(mq.matches)
    return () => {
      if (mq.removeEventListener) {
        mq.removeEventListener('change', onChange)
      } else {
        (mq as any).removeListener(onChange)
      }
    }
  }, [breakpoint])

  return isMobile
}
