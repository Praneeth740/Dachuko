let recorder = null
let recordedChunks = []
let mediaStream = null
let audioContext = null
let stopTimer = null
let capturePayload = null
let accessToken = null
let stopped = false

const API_BASE_URL = 'http://127.0.0.1:8000'
const MAX_RECORDING_MS = 90_000

console.log('[Dachuko] OFFSCREEN ENVIRONMENT:', {
  href: location.href,
  chromeAvailable: typeof chrome !== 'undefined',
  runtimeId: chrome?.runtime?.id,
  storageAvailable: Boolean(chrome?.storage),
  localAvailable: Boolean(chrome?.storage?.local),
})

function updateStatus(status, message) {
  return chrome.runtime.sendMessage({
    action: 'offscreenStatusUpdate',
    status,
    message,
  })
}

async function startRecording(message) {
  if (recorder?.state === 'recording') {
    throw new Error('An Instagram audio capture is already running.')
  }

  capturePayload = message.payload
  accessToken = message.token
  recordedChunks = []
  stopped = false

  try {
    mediaStream = await navigator.mediaDevices.getUserMedia({
      audio: {
        mandatory: {
          chromeMediaSource: 'tab',
          chromeMediaSourceId: message.streamId,
        },
      },
      video: false,
    })

    audioContext = new AudioContext()
    const source = audioContext.createMediaStreamSource(mediaStream)
    source.connect(audioContext.destination)

    const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
      ? 'audio/webm;codecs=opus'
      : 'audio/webm'
    recorder = new MediaRecorder(mediaStream, { mimeType })
    recorder.ondataavailable = (event) => {
      if (event.data?.size) recordedChunks.push(event.data)
    }
    recorder.onstop = uploadRecording
    recorder.start(1000)

    stopTimer = setTimeout(() => stopRecording(), MAX_RECORDING_MS)
    await updateStatus('recording', 'Recording Reel audio. Keep the Reel open while it plays.')
    return { started: true }
  } catch (error) {
    console.error('[Dachuko] OFFSCREEN START FAILED:', error)
    console.error('[Dachuko] Capture details:', {
      hasStreamId: Boolean(message.streamId),
      mediaDevicesAvailable: Boolean(navigator.mediaDevices),
      getUserMediaAvailable: Boolean(navigator.mediaDevices?.getUserMedia),
      mediaRecorderAvailable: typeof MediaRecorder !== 'undefined',
    })
    await releaseCaptureResources()
    throw error
  }
}

async function stopRecording() {
  if (stopped) return
  stopped = true
  clearTimeout(stopTimer)

  if (recorder && recorder.state !== 'inactive') {
    recorder.stop()
  } else {
    await uploadRecording()
  }
}

async function uploadRecording() {
  clearTimeout(stopTimer)
  try {
    console.log('[Dachuko] Recording chunks:', recordedChunks.length)
    console.log(
      '[Dachuko] Chunk sizes:',
      recordedChunks.map((chunk) => chunk.size),
    )
    const blob = new Blob(recordedChunks, { type: 'audio/webm' })
    await chrome.runtime.sendMessage({
      action: 'offscreenDebugUpdate',
      debug: {
        stage: 'recording_finished',
        chunks: recordedChunks.length,
        chunkSizes: recordedChunks.map((chunk) => chunk.size),
        blobSize: blob.size,
        tracks: mediaStream?.getAudioTracks().map((track) => ({
          enabled: track.enabled,
          muted: track.muted,
          readyState: track.readyState,
        })),
        updatedAt: Date.now(),
      },
    })
    console.log('[Dachuko] Final audio size:', blob.size)
    console.log('[Dachuko] Recorder state:', recorder?.state)
    console.log(
      '[Dachuko] Audio tracks:',
      mediaStream?.getAudioTracks().map((track) => ({
        enabled: track.enabled,
        muted: track.muted,
        readyState: track.readyState,
      })),
    )

    const formData = new FormData()
    formData.append('url', capturePayload.url)
    formData.append('title', capturePayload.title || 'Instagram Reel')
    formData.append('text', capturePayload.text)
    formData.append('author', capturePayload.author || '')

    if (blob.size > 0) formData.append('audio', blob, 'instagram-reel.webm')

    await updateStatus('uploading', 'Uploading the Reel caption and audio to Dachuko...')
    const response = await fetch(`${API_BASE_URL}/api/documents/capture-instagram`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${accessToken}` },
      body: formData,
    })
    const responseText = await response.text()
    let result = {}
    try {
      result = responseText ? JSON.parse(responseText) : {}
    } catch {
      result = {}
    }
    if (!response.ok) {
      const detail = result.detail || result.error?.message
      throw new Error(
        typeof detail === 'string'
          ? detail
          : detail
            ? JSON.stringify(detail)
            : `Request failed (${response.status})`,
      )
    }

    await updateStatus(
      'saved',
      blob.size > 0
        ? 'Reel saved. Dachuko is transcribing and indexing it.'
        : 'Reel caption saved. Audio was unavailable.',
    )
    chrome.runtime.sendMessage({ action: 'instagramCaptureFinished', success: true })
  } catch (error) {
    console.error('[Dachuko] AUDIO UPLOAD FAILED:', error)
    await updateStatus(
      'error',
      error instanceof Error ? error.message : 'Instagram capture failed.',
    )
    chrome.runtime.sendMessage({ action: 'instagramCaptureFinished', success: false })
  } finally {
    await releaseCaptureResources()
  }
}

async function releaseCaptureResources() {
  if (mediaStream) {
    mediaStream.getTracks().forEach((track) => track.stop())
    mediaStream = null
  }
  if (audioContext) {
    await audioContext.close().catch(() => {})
    audioContext = null
  }
  recorder = null
  recordedChunks = []
  capturePayload = null
  accessToken = null
  stopped = false
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message.target !== 'offscreen') return false

  if (message.action === 'startRecording') {
    startRecording(message)
      .then(sendResponse)
      .catch((error) => sendResponse({
        error: error instanceof Error ? error.message : 'Could not start audio capture.',
      }))
    return true
  }

  if (message.action === 'stopRecording') {
    stopRecording()
      .then(() => sendResponse({ stopped: true }))
      .catch((error) => sendResponse({
        error: error instanceof Error ? error.message : 'Could not stop capture.',
      }))
    return true
  }

  return false
})
