// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest'
const auth = vi.hoisted(() => ({ getSession: vi.fn() }))
vi.mock('../src/auth', () => ({ supabase: { auth } }))
afterEach(() => { vi.unstubAllEnvs(); vi.unstubAllGlobals(); vi.resetModules(); vi.clearAllMocks(); vi.useRealTimers() })
it('sends authentication and audio directly to the configured backend, preserving content type', async () => {
  vi.stubEnv('VITE_API_BASE_URL','https://api.example.test/')
  auth.getSession.mockResolvedValue({ data: { session: { access_token: 'test-access-token' } }, error: null })
  const fetch = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ text: 'Answer' }) })
  vi.stubGlobal('fetch',fetch)
  const { api } = await import('../src/api')
  const audio = new Blob(['test audio'],{type:'audio/webm'})
  await api('/api/speech/transcribe',{method:'POST',headers:{'Content-Type':'audio/webm'},body:audio})
  expect(fetch.mock.calls[0][0]).toBe('https://api.example.test/api/speech/transcribe')
  const request=fetch.mock.calls[0][1]
  expect(request.headers.get('Authorization')).toBe('Bearer test-access-token')
  expect(request.headers.get('Content-Type')).toBe('audio/webm')
  expect(request.body).toBe(audio)
})
it('keeps relative API paths for local development without sending an empty bearer header',async () => {
  vi.stubEnv('VITE_API_BASE_URL','')
  auth.getSession.mockResolvedValue({data:{session:null},error:null})
  const fetch=vi.fn().mockResolvedValue({ok:true,json:async()=>({status:'ok'})})
  vi.stubGlobal('fetch',fetch)
  const {api}=await import('../src/api')
  await api('/api/health')
  expect(fetch.mock.calls[0][0]).toBe('/api/health')
  expect(fetch.mock.calls[0][1].headers.has('Authorization')).toBe(false)
})

it('preserves quota retry metadata and never automatically replays POST',async()=>{
  auth.getSession.mockResolvedValue({data:{session:null},error:null})
  const fetch=vi.fn().mockResolvedValue({ok:false,status:429,headers:new Headers({'Retry-After':'45'}),json:async()=>({detail:'Daily request budget reached.',code:'usage_limit'})})
  vi.stubGlobal('fetch',fetch)
  const {api,ApiError}=await import('../src/api')
  try {await api('/api/interviews',{method:'POST'});throw new Error('Expected rejection')}
  catch(error){expect(error).toBeInstanceOf(ApiError);expect((error as InstanceType<typeof ApiError>).retryAfterSeconds).toBe(45)}
  expect(fetch).toHaveBeenCalledTimes(1)
})
it('turns Render HTML startup failures into a useful cold-start message',async()=>{
  auth.getSession.mockResolvedValue({data:{session:null},error:null})
  vi.stubGlobal('fetch',vi.fn().mockResolvedValue({ok:false,status:503,headers:new Headers(),json:async()=>{throw new Error('HTML response')}}))
  const {api}=await import('../src/api')
  await expect(api('/api/health')).rejects.toThrow(/waking up/)
})
it('distinguishes timeouts and never exposes raw networking errors',async()=>{
  auth.getSession.mockResolvedValue({data:{session:null},error:null})
  const fetch=vi.fn().mockRejectedValue(new DOMException('internal transport text','TimeoutError'))
  vi.stubGlobal('fetch',fetch)
  const {api}=await import('../src/api')
  await expect(api('/api/interviews',{method:'POST'})).rejects.toThrow(/Check saved progress/)
  expect(fetch).toHaveBeenCalledTimes(1)
})

it('public connection checks do not wait for a stalled auth session',async()=>{
  auth.getSession.mockReturnValue(new Promise(()=>{}))
  const fetch=vi.fn().mockResolvedValue({ok:true,json:async()=>({status:'ok'})})
  vi.stubGlobal('fetch',fetch)
  const {api}=await import('../src/api')
  await expect(api('/api/health')).resolves.toEqual({status:'ok'})
  expect(auth.getSession).not.toHaveBeenCalled()
  expect(fetch).toHaveBeenCalledTimes(1)
})
it('a stalled auth refresh cannot leave a protected request pending forever',async()=>{
  vi.useFakeTimers()
  auth.getSession.mockReturnValue(new Promise(()=>{}))
  const fetch=vi.fn();vi.stubGlobal('fetch',fetch)
  const {api}=await import('../src/api')
  const pending=expect(api('/api/interviews',{method:'POST'})).rejects.toThrow(/sign-in session/)
  await vi.advanceTimersByTimeAsync(10_000)
  await pending
  expect(fetch).not.toHaveBeenCalled()
})
it('connection checks use a short timeout while generation keeps its longer deadline',async()=>{
  auth.getSession.mockResolvedValue({data:{session:null},error:null})
  const timeouts=vi.spyOn(AbortSignal,'timeout')
  vi.stubGlobal('fetch',vi.fn().mockResolvedValue({ok:true,json:async()=>({status:'ok'})}))
  const {api}=await import('../src/api')
  await api('/api/health')
  await api('/api/interviews',{method:'POST'})
  expect(timeouts.mock.calls.map(call=>call[0])).toEqual([20_000,240_000])
  timeouts.mockRestore()
})

it('uncertain DELETE requests instruct history refresh and are never replayed',async()=>{
 auth.getSession.mockResolvedValue({data:{session:{access_token:'test-token'}},error:null})
 const fetch=vi.fn().mockRejectedValue(new DOMException('Timeout','TimeoutError'))
 vi.stubGlobal('fetch',fetch)
 const {api}=await import('../src/api')
 await expect(api('/api/interviews/one',{method:'DELETE'})).rejects.toThrow(/Refresh history/)
 expect(fetch).toHaveBeenCalledTimes(1)
})
