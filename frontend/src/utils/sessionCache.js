import { neurorouteApi } from '../api/client'

const THREAD_CACHE_KEY = 'neuroroute_thread_cache_v1'
const MAX_CACHED_THREADS = 20

const memoryCache = new Map()
const inflightFetches = new Map()
let storageHydrated = false

function hydrateFromStorage() {
  if (storageHydrated) return
  storageHydrated = true
  try {
    const raw = localStorage.getItem(THREAD_CACHE_KEY)
    if (!raw) return
    const entries = JSON.parse(raw)
    if (!Array.isArray(entries)) return
    for (const item of entries) {
      if (item && typeof item.uid === 'string' && Array.isArray(item.messages)) {
        memoryCache.set(item.uid, {
          messages: item.messages,
          updatedAt: item.updatedAt || null,
        })
      }
    }
  } catch {
    // Ignore corrupted storage
  }
}

function persistToStorage() {
  try {
    const serialized = Array.from(memoryCache.entries()).map(([uid, val]) => ({
      uid,
      messages: val.messages,
      updatedAt: val.updatedAt,
    }))
    localStorage.setItem(THREAD_CACHE_KEY, JSON.stringify(serialized))
  } catch {
    // If localStorage quota is exceeded, trim to the 6 most recent threads and retry once
    try {
      const trimmed = Array.from(memoryCache.entries())
        .slice(-6)
        .map(([uid, val]) => ({ uid, messages: val.messages, updatedAt: val.updatedAt }))
      localStorage.setItem(THREAD_CACHE_KEY, JSON.stringify(trimmed))
    } catch {
      // Ignore storage errors; memoryCache remains active
    }
  }
}

export function getCachedSession(sessionUid) {
  if (!sessionUid) return null
  hydrateFromStorage()
  const hit = memoryCache.get(sessionUid)
  if (!hit) return null
  // Refresh LRU order
  memoryCache.delete(sessionUid)
  memoryCache.set(sessionUid, hit)
  return hit
}

export function setCachedSession(sessionUid, messages, updatedAt = null) {
  if (!sessionUid || !Array.isArray(messages)) return
  hydrateFromStorage()
  if (memoryCache.has(sessionUid)) {
    memoryCache.delete(sessionUid)
  }
  memoryCache.set(sessionUid, { messages, updatedAt })
  while (memoryCache.size > MAX_CACHED_THREADS) {
    const oldestKey = memoryCache.keys().next().value
    if (oldestKey === undefined) break
    memoryCache.delete(oldestKey)
  }
  persistToStorage()
}

export function evictCachedSession(sessionUid) {
  if (!sessionUid) return
  hydrateFromStorage()
  if (memoryCache.delete(sessionUid)) {
    persistToStorage()
  }
}

export function fetchSessionDeduped(sessionUid) {
  if (!sessionUid) return Promise.resolve(null)
  const existing = inflightFetches.get(sessionUid)
  if (existing) return existing

  const promise = neurorouteApi
    .getSession(sessionUid)
    .then((res) => {
      if (res?.session) {
        setCachedSession(sessionUid, res.session.messages || [], res.session.updated_at || null)
      }
      return res
    })
    .finally(() => {
      inflightFetches.delete(sessionUid)
    })

  inflightFetches.set(sessionUid, promise)
  return promise
}

export function prefetchSession(sessionUid, expectedUpdatedAt = null) {
  if (!sessionUid) return
  const cached = getCachedSession(sessionUid)
  if (cached && (!expectedUpdatedAt || cached.updatedAt === expectedUpdatedAt)) {
    return
  }
  fetchSessionDeduped(sessionUid).catch(() => {})
}
