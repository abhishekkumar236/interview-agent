"use client"

import { useCallback, useEffect, useRef, useState } from "react"

import { recordingToWav } from "@/lib/audio/wav"

export type RecorderStatus = "idle" | "starting" | "recording" | "preparing"

/** Whether this browser can record at all (Firefox, Chrome, Edge and Safari can). */
export function canRecord(): boolean {
  return (
    typeof window !== "undefined" &&
    typeof navigator.mediaDevices?.getUserMedia === "function" &&
    typeof window.MediaRecorder === "function"
  )
}

/**
 * Records from the microphone and gives back a 16 kHz mono WAV.
 * Shows `level` (0..1, for a meter) and `seconds`; stops by itself at `maxSeconds`
 * and hands the recording to `onAutoStop`. The microphone is released when done.
 */
export function useRecorder({
  maxSeconds,
  onAutoStop,
}: {
  maxSeconds: number
  onAutoStop: (wav: Blob) => void
}) {
  const [status, setStatus] = useState<RecorderStatus>("idle")
  const [seconds, setSeconds] = useState(0)
  const [level, setLevel] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const session = useRef<{
    recorder: MediaRecorder
    stream: MediaStream
    audio: AudioContext
    timer: number
    frame: number
    startedAt: number
  } | null>(null)
  const autoStop = useRef(onAutoStop)
  useEffect(() => {
    autoStop.current = onAutoStop
  }, [onAutoStop])

  const release = useCallback(() => {
    const current = session.current
    session.current = null
    if (!current) return
    window.clearInterval(current.timer)
    window.cancelAnimationFrame(current.frame)
    current.stream.getTracks().forEach((track) => track.stop())
    void current.audio.close()
    setLevel(0)
  }, [])

  const finish = useCallback((): Promise<Blob | null> => {
    const current = session.current
    if (!current || current.recorder.state === "inactive")
      return Promise.resolve(null)
    setStatus("preparing")
    const chunks: Blob[] = []
    return new Promise<Blob | null>((resolve) => {
      current.recorder.ondataavailable = (event) => chunks.push(event.data)
      current.recorder.onstop = async () => {
        release()
        try {
          resolve(
            await recordingToWav(
              new Blob(chunks, { type: current.recorder.mimeType }),
            ),
          )
        } catch {
          setError(
            "That recording couldn't be read. Try again, or type your answer.",
          )
          resolve(null)
        } finally {
          setStatus("idle")
        }
      }
      current.recorder.stop()
    })
  }, [release])

  const start = useCallback(async () => {
    if (session.current) return
    setError(null)
    setSeconds(0)
    setStatus("starting")
    let stream: MediaStream
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          channelCount: 1,
        },
      })
    } catch (reason) {
      setStatus("idle")
      setError(microphoneError(reason))
      return
    }

    // A live level meter, so the user can see the microphone is hearing them.
    const audio = new AudioContext()
    const analyser = audio.createAnalyser()
    analyser.fftSize = 512
    audio.createMediaStreamSource(stream).connect(analyser)
    const samples = new Float32Array(analyser.fftSize)
    const recorder = new MediaRecorder(stream)
    const startedAt = performance.now()

    const measure = () => {
      analyser.getFloatTimeDomainData(samples)
      const rms = Math.sqrt(
        samples.reduce((sum, s) => sum + s * s, 0) / samples.length,
      )
      setLevel(Math.min(1, rms * 4))
      if (session.current)
        session.current.frame = window.requestAnimationFrame(measure)
    }
    const timer = window.setInterval(() => {
      const elapsed = (performance.now() - startedAt) / 1000
      setSeconds(Math.floor(elapsed))
      if (elapsed >= maxSeconds) {
        void finish().then((wav) => wav && autoStop.current(wav))
      }
    }, 250)

    session.current = { recorder, stream, audio, timer, frame: 0, startedAt }
    recorder.start()
    session.current.frame = window.requestAnimationFrame(measure)
    setStatus("recording")
  }, [finish, maxSeconds])

  /** Stops and returns the WAV (or null if nothing usable was recorded). */
  const stop = finish

  /** Stops and throws the recording away. */
  const cancel = useCallback(() => {
    const current = session.current
    if (current && current.recorder.state !== "inactive") {
      current.recorder.onstop = null
      current.recorder.stop()
    }
    release()
    setStatus("idle")
  }, [release])

  // Leaving the page releases the microphone.
  useEffect(() => release, [release])

  return { status, seconds, level, error, start, stop, cancel }
}

function microphoneError(reason: unknown): string {
  const name = reason instanceof DOMException ? reason.name : ""
  if (name === "NotAllowedError" || name === "SecurityError") {
    return "Microphone access is blocked. Allow it in your browser's site settings, or type your answer."
  }
  if (name === "NotFoundError" || name === "OverconstrainedError") {
    return "No microphone found. Connect one, or type your answer."
  }
  return "The microphone couldn't start. Try again, or type your answer."
}
