const loginSection = document.getElementById('login-section')
const saveSection = document.getElementById('save-section')
const loginForm = document.getElementById('login-form')
const loginButton = document.getElementById('login-button')
const saveButton = document.getElementById('save-button')
const messageBox = document.getElementById('message')

let currentTab = null

function showMessage(message, type = '') {
  messageBox.textContent = message
  messageBox.className = `message ${type}`
}

async function send(action, data = {}) {
  const response = await chrome.runtime.sendMessage({ action, ...data })
  if (response?.error) throw new Error(response.error)
  return response
}

async function initialize() {
  const tabs = await chrome.tabs.query({ active: true, currentWindow: true })
  currentTab = tabs[0] || null
  document.getElementById('page-title').textContent = currentTab?.title || 'Untitled page'
  document.getElementById('page-url').textContent = currentTab?.url || ''

  const session = await send('getSession')
  if (session.authenticated) {
    showSaveSection(session.email)
  } else {
    loginSection.classList.remove('hidden')
    saveSection.classList.add('hidden')
  }
}

function showSaveSection(email) {
  loginSection.classList.add('hidden')
  saveSection.classList.remove('hidden')
  document.getElementById('account-email').textContent = email
}

loginForm.addEventListener('submit', async (event) => {
  event.preventDefault()
  loginButton.disabled = true
  loginButton.textContent = 'Connecting...'
  try {
    const email = document.getElementById('email').value
    const password = document.getElementById('password').value
    await send('login', { email, password })
    const session = await send('getSession')
    showSaveSection(session.email)
    showMessage('Your Dachuko account is connected.', 'success')
    loginForm.reset()
  } catch (error) {
    showMessage(error.message, 'error')
  } finally {
    loginButton.disabled = false
    loginButton.textContent = 'Connect account'
  }
})

saveButton.addEventListener('click', async () => {
  if (!currentTab?.url) {
    showMessage('Could not detect the current webpage.', 'error')
    return
  }

  saveButton.disabled = true
  saveButton.textContent = 'Saving...'
  try {
    const isInstagram = /^https:\/\/(www\.)?instagram\.com\//i.test(currentTab.url)
    if (isInstagram) {
      if (!currentTab.id) throw new Error('Could not detect the Instagram tab.')
      let captured
      try {
        captured = await chrome.tabs.sendMessage(currentTab.id, {
          action: 'extractInstagram',
        })
      } catch {
        throw new Error('Refresh the Instagram tab, then try saving again.')
      }
      if (captured?.error) throw new Error(captured.error)
      const result = await send('saveInstagram', {
        tabId: currentTab.id,
        payload: {
          url: currentTab.url,
          title: captured.title,
          text: captured.text,
          author: captured.author,
        },
      })
      if (result.captureStarted) {
        showMessage(
          'Recording ready. Play the Reel normally. Dachuko will upload its audio when it finishes.',
          'success',
        )
        saveButton.textContent = 'Recording...'
      } else {
        showMessage(
          `Caption saved. Audio unavailable: ${result.captureError || 'Unknown error'}`,
          'error',
        )
        saveButton.textContent = 'Caption saved'
      }
    } else {
      await send('savePage', { url: currentTab.url })
      showMessage('Page saved! Dachuko is processing it in the background.', 'success')
      saveButton.textContent = 'Saved ✓'
    }
  } catch (error) {
    if (error.message.toLowerCase().includes('already saved')) {
      showMessage('This item is already in your Library.', 'success')
      saveButton.textContent = 'Already saved ✓'
    } else {
      showMessage(error.message, 'error')
      saveButton.textContent = 'Save to Library'
    }
  } finally {
    saveButton.disabled = false
  }
})

chrome.storage.onChanged.addListener((changes, area) => {
  if (area !== 'local' || !changes.last_instagram_capture) return
  const capture = changes.last_instagram_capture.newValue
  if (!capture) return
  showMessage(capture.message, capture.status === 'error' ? 'error' : 'success')
  if (capture.status === 'saved') saveButton.textContent = 'Saved ✓'
  if (capture.status === 'error') saveButton.textContent = 'Try again'
})

document.getElementById('logout-button').addEventListener('click', async () => {
  try {
    await send('logout')
    saveSection.classList.add('hidden')
    loginSection.classList.remove('hidden')
    showMessage('You have disconnected your account.')
  } catch (error) {
    showMessage(error.message, 'error')
  }
})

document.getElementById('open-library').addEventListener('click', () => {
  chrome.tabs.create({ url: 'http://localhost:5173' })
})

initialize().catch((error) => {
  loginSection.classList.add('hidden')
  saveSection.classList.add('hidden')
  showMessage(error.message, 'error')
})
