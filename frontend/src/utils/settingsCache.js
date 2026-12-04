import { neurorouteApi } from '../api/client'

const SETTINGS_CACHE_KEY = 'neuroroute_settings_cache_v1'

let memorySettings = null
let storageHydrated = false
let inflightSettingsFetch = null

function hydrateFromStorage() {
  if (storageHydrated) return
  storageHydrated = true
  try {
    const raw = localStorage.getItem(SETTINGS_CACHE_KEY)
    if (!raw) return
    const parsed = JSON.parse(raw)
    if (parsed && typeof parsed === 'object') {
      memorySettings = parsed
    }
  } catch {
    // Ignore storage read/parse errors
  }
}

export function getCachedSettings() {
  hydrateFromStorage()
  return memorySettings
}

export function setCachedSettings(data) {
  if (!data || typeof data !== 'object') return
  storageHydrated = true
  memorySettings = data
  try {
    localStorage.setItem(SETTINGS_CACHE_KEY, JSON.stringify(data))
  } catch {
    // Ignore storage quota errors
  }
}

export function fetchSettingsCached() {
  if (inflightSettingsFetch) return inflightSettingsFetch
  inflightSettingsFetch = neurorouteApi
    .getSettings()
    .then((res) => {
      if (res) setCachedSettings(res)
      return res
    })
    .finally(() => {
      inflightSettingsFetch = null
    })
  return inflightSettingsFetch
}

export function prefetchSettings() {
  if (getCachedSettings()) return
  fetchSettingsCached().catch(() => {})
}
