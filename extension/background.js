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
    throw new Error(
      data.detail || data.error?.message || `Request failed (${response.status})`,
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

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  const handleMessage = async () => {
    switch (message.action) {
      case 'login':
        return login(message.email, message.password)
      case 'getSession':
        return getSession()
      case 'savePage':
        return savePage(message.url)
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
