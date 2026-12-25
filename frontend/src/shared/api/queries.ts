import { QueryClient, useQuery, useQueryClient, useMutation } from '@tanstack/react-query'
import { api, type Operation, type Result, type JsonInput } from './client'
export function createClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { staleTime: 10_000, gcTime: 120_000, retry: false, refetchIntervalInBackground: false },
      mutations: { retry: false, gcTime: 0, networkMode: 'always' },
    },
  })
}
type Readable = { [K in Operation]: Result<K> extends never ? never : K }[Operation]
type Route<P extends Operation> = P extends `/api/v1${infer Rest}` ? Rest : never
type PathNames<P extends string> = P extends `${string}{${infer Key}}${infer Rest}`
  ? Key | PathNames<Rest>
  : never
export function buildPath<P extends string>(
  path: P,
  params: Record<PathNames<P>, string>,
  query?: URLSearchParams,
) {
  const resolved = path.replace(/\{(\w+)\}/g, (_, k: PathNames<P>) => encodeURIComponent(params[k]))
  return query?.size ? resolved + '?' + query : resolved
}
type ReadOptions<T> = {
  enabled?: boolean
  interval?: number | ((data: T | undefined) => number | false)
  query?: URLSearchParams
  fresh?: number
}
export function useRead<P extends Route<Readable>>(
  path: P,
  params: Record<PathNames<P>, string>,
  opts: ReadOptions<Result<`/api/v1${P}`>> = {},
) {
  type Data = Result<`/api/v1${P}`>
  const url = buildPath(path, params, opts.query)
  const poll = opts.interval
  return useQuery<Data>({
    queryKey: [path.split('/')[1], url],
    enabled: opts.enabled ?? true,
    queryFn: async ({ signal }) => (await api<Data>(url, { signal })).data,
    refetchInterval: typeof poll === 'function' ? (q) => poll(q.state.data) : poll,
    staleTime: opts.fresh ?? 10000,
  })
}
export function useInvalidate() {
  const client = useQueryClient()
  return (...groups: string[]) =>
    client.invalidateQueries({ predicate: (q) => groups.includes(String(q.queryKey[0])) })
}
export function useCommand<P extends Route<Operation>>(path: P, refresh: string[]) {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: ({
      body,
      headers,
      params,
    }: {
      body: JsonInput<`/api/v1${P}`>
      headers?: HeadersInit
      params: Record<PathNames<P>, string>
    }) =>
      api<Result<`/api/v1${P}`, 'post'>>(buildPath(path, params), {
        method: 'POST',
        headers,
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      void invalidate(...refresh)
    },
  })
}
