"use client"

import { useCallback, useSyncExternalStore } from "react"

import { canRecord } from "./use-recorder"

const KEY = "interview-voice-mode"
const listeners = new Set<() => void>()

function read(): boolean {
  try {
    const stored = window.localStorage.getItem(KEY)
    // First visit: on, if this browser can record.
    return stored === null ? canRecord() : stored === "on"
  } catch {
    return canRecord() // storage blocked (private mode): just use the default
  }
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

/**
 * Voice mode on/off, remembered in this browser. useSyncExternalStore gives "off" while
 * rendering on the server and the stored value in the browser, without a hydration mismatch.
 */
export function useVoiceMode() {
  const enabled = useSyncExternalStore(subscribe, read, () => false)
  const setEnabled = useCallback((value: boolean) => {
    try {
      window.localStorage.setItem(KEY, value ? "on" : "off")
    } catch {
      // Not remembered, but still switched for this page.
    }
    listeners.forEach((listener) => listener())
  }, [])
  return { enabled: enabled && canRecord(), setEnabled, available: canRecord() }
}
