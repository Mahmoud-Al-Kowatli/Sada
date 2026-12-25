import { useEffect, useState } from 'react'
export function useDebounced(input: string, delay = 300) {
  const [value, set] = useState(input)
  useEffect(() => {
    const id = setTimeout(() => set(input), delay)
    return () => clearTimeout(id)
  }, [input, delay])
  return value
}
