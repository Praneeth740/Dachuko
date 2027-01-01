const API_BASE_URL = 'http://127.0.0.1:8000'

async function apiRequest(path, options = {}, authenticated = true) {
  const stored = await chrome.storage.local.get(['access_token'])
  const token = stored.access_token
  const headers = {
    'Content-Type': 'application/json',
    ...(authenticated && token
      ? { Authorization: `Bearer ${token}` }
      : {}),
    ...options.headers,
  }

  let response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
    })
  } catch {
    throw new Error('Could not reach Dachuko. Check that the backend is running.')
  }

  const text = await response.text()
  let data = {}
  try {
    data = text ? JSON.parse(text) : {}
  } catch {
    data = {}
  }

  if (!response.ok) {
    if (response.status === 401 && authenticated) {
      await chrome.storage.local.remove('access_token')
    }
    const detail = data.detail || data.error?.message

    throw new Error(
      typeof detail === 'string'
        ? detail
        : detail
          ? JSON.stringify(detail)
          : `Request failed (${response.status})`,
    )
  }

  return data
}

async function login(email, password) {
  const data = await apiRequest(
    '/api/auth/login',
    {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    },
    false,
  )
  await chrome.storage.local.set({ access_token: data.access_token })
  return data
}

async function getSession() {
  const stored = await chrome.storage.local.get(['access_token'])
  if (!stored.access_token) return { authenticated: false }

  try {
    const user = await apiRequest('/api/auth/me')
    return { authenticated: true, email: user.email }
  } catch (error) {
    const message = error instanceof Error ? error.message : ''
    if (/could not reach Dachuko/i.test(message)) throw error
    await chrome.storage.local.remove('access_token')
    return { authenticated: false }
  }
}

async function savePage(url) {
  if (!url || !/^https?:\/\//i.test(url)) {
    throw new Error('This page cannot be saved. Open a webpage first.')
  }

  return apiRequest('/api/documents', {
    method: 'POST',
    body: JSON.stringify({ url }),
  })
}

async function saveInstagramCaptionOnly(payload, token) {
  const formData = new FormData()
  formData.append('url', payload.url)
  formData.append('title', payload.title || 'Instagram Reel')
  formData.append('text', payload.text)
  formData.append('author', payload.author || '')
  const response = await fetch(`${API_BASE_URL}/api/documents/capture-instagram`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` },
    body: formData,
  })
  const body = await response.text()
  let data = {}
  try {
    data = body ? JSON.parse(body) : {}
  } catch {
    data = {}
  }
  if (!response.ok) {
    const detail = data.detail || data.error?.message
    throw new Error(
      typeof detail === 'string'
        ? detail
        : detail
          ? JSON.stringify(detail)
          : `Request failed (${response.status})`,
    )
  }
  return data
}

async function cleanupOldCapture() {
  try {
    if (await chrome.offscreen.hasDocument()) {
      await chrome.offscreen.closeDocument()
    }
  } catch (error) {
    console.warn('[Dachuko] Previous capture cleanup:', error)
  }
}

async function saveInstagram(payload, tabId) {
  if (!payload?.url || !/^https:\/\/(www\.)?instagram\.com\//i.test(payload.url)) {
    throw new Error('Open an Instagram page first.')
  }
  if (!payload.text?.trim()) {
    throw new Error('No accessible Instagram caption was found.')
  }
  if (!Number.isInteger(tabId)) {
    throw new Error('Could not detect the Instagram tab.')
  }

  const stored = await chrome.storage.local.get(['access_token'])
  if (!stored.access_token) {
    throw new Error('Connect your Dachuko account first.')
  }

  await cleanupOldCapture()
  try {
    console.log('[Dachuko] Requesting tab capture stream')
    const streamId = await chrome.tabCapture.getMediaStreamId({
      targetTabId: tabId,
    })

    await chrome.offscreen.createDocument({
      url: 'offscreen.html',
      reasons: ['USER_MEDIA'],
      justification: 'Record audio from the Instagram Reel selected by the user.',
    })

    const recording = await chrome.runtime.sendMessage({
      target: 'offscreen',
      action: 'startRecording',
      streamId,
      token: stored.access_token,
      payload,
    })
    if (recording?.error || !recording?.started) {
      throw new Error(recording?.error || 'Offscreen recorder did not start.')
    }

    const playback = await chrome.tabs.sendMessage(tabId, {
      action: 'armInstagramPlayback',
    })
    if (playback?.error) {
      throw new Error(playback.error)
    }

    await chrome.storage.local.set({
      last_instagram_capture: {
        status: 'recording',
        message: 'Recording is ready. Play the Reel; Dachuko will save its audio when it finishes.',
        updated_at: Date.now(),
      },
    })

    return { captureStarted: true }
  } catch (error) {
    console.error('[Dachuko] Audio capture setup failed:', error)
    await cleanupOldCapture()
    await saveInstagramCaptionOnly(payload, stored.access_token)
    await chrome.storage.local.set({
      last_instagram_capture: {
        status: 'saved',
        message: `Caption saved; audio capture failed: ${error.message}`,
        updated_at: Date.now(),
      },
    })
    return {
      captureStarted: false,
      captureError: error.message,
    }
  }
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message.target === 'offscreen') return false

  const handleMessage = async () => {
    switch (message.action) {
      case 'login':
        return login(message.email, message.password)
      case 'getSession':
        return getSession()
      case 'savePage':
        return savePage(message.url)
      case 'saveInstagram':
        return saveInstagram(message.payload, message.tabId)
      case 'instagramVideoEnded':
        return chrome.runtime.sendMessage({ target: 'offscreen', action: 'stopRecording' })
      case 'instagramCaptureFinished': {
        const capture = await chrome.storage.local.get(['last_instagram_capture'])
        await chrome.storage.local.set({
          last_instagram_capture: {
            ...(capture.last_instagram_capture || {}),
            status: message.success ? 'saved' : 'error',
            updated_at: Date.now(),
          },
        })
        if (await chrome.offscreen.hasDocument()) await chrome.offscreen.closeDocument()
        return { success: true }
      }
      case 'offscreenStatusUpdate':
        await chrome.storage.local.set({
          last_instagram_capture: {
            status: message.status,
            message: message.message,
            updated_at: Date.now(),
          },
        })
        return { success: true }
      case 'offscreenDebugUpdate':
        await chrome.storage.local.set({ dachuko_audio_debug: message.debug })
        return { success: true }
      case 'logout':
        await chrome.storage.local.remove('access_token')
        return { success: true }
      default:
        throw new Error('Unknown extension action.')
    }
  }

  handleMessage()
    .then(sendResponse)
    .catch((error) => {
      sendResponse({
        error: error instanceof Error ? error.message : 'Something went wrong.',
      })
    })
  return true
})
