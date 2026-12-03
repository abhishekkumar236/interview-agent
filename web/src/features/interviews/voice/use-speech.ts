"use client"

import { useCallback, useEffect, useState } from "react"

/** Whether this browser can speak (every current browser can). */
export function canSpeak(): boolean {
  return typeof window !== "undefined" && "speechSynthesis" in window
}

// Better-sounding voices that browsers commonly ship; the first match wins.
const PREFERRED = [
  /natural/i,
  /google/i,
  /samantha/i,
  /aria/i,
  /jenny/i,
  /daniel/i,
]

function pickVoice(): SpeechSynthesisVoice | null {
  const english = window.speechSynthesis
    .getVoices()
    .filter((voice) => voice.lang.toLowerCase().startsWith("en"))
  for (const pattern of PREFERRED) {
    const match = english.find((voice) => pattern.test(voice.name))
    if (match) return match
  }
  return english[0] ?? null
}

/**
 * Reads text aloud with the browser's built-in voice (no server, no cost). Quality
 * depends on the device; the text stays on screen either way.
 */
export function useSpeech() {
  const [speaking, setSpeaking] = useState(false)

  const cancel = useCallback(() => {
    if (!canSpeak()) return
    window.speechSynthesis.cancel()
    setSpeaking(false)
  }, [])

  const speak = useCallback((text: string) => {
    if (!canSpeak() || !text.trim()) return
    window.speechSynthesis.cancel() // never talk over ourselves
    const utterance = new SpeechSynthesisUtterance(text)
    const voice = pickVoice()
    if (voice) utterance.voice = voice
    utterance.rate = 1
    utterance.onstart = () => setSpeaking(true)
    utterance.onend = () => setSpeaking(false)
    utterance.onerror = () => setSpeaking(false)
    window.speechSynthesis.speak(utterance)
  }, [])

  // Stop talking when the user leaves the page.
  useEffect(() => cancel, [cancel])

  return { speak, cancel, speaking }
}
