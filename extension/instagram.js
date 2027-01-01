function getMeta(property) {
  return document.querySelector(`meta[property="${property}"]`)
    ?.getAttribute('content')?.trim() || ''
}

function getMetaName(name) {
  return document.querySelector(`meta[name="${name}"]`)
    ?.getAttribute('content')?.trim() || ''
}

function extractInstagramContent() {
  const article = document.querySelector('article')
  const articleText = article?.innerText?.trim() || ''
  const description = getMeta('og:description') || getMetaName('description')
  const author = article?.querySelector('header a')?.innerText?.trim() || null

  const pageTitle = (document.title || '')
    .replace(/\s*[•|]\s*Instagram.*$/i, '')
    .trim()

  const title = (
    pageTitle || (author ? `Instagram Reel by ${author}` : 'Instagram Reel')
  ).slice(0, 200)

  const text = [articleText, description]
    .filter(Boolean)
    .filter((value, index, array) => array.indexOf(value) === index)
    .join('\n\n')
    .slice(0, 25000)
    .trim()

  if (text.length < 20) {
    throw new Error('Could not find accessible Reel caption text.')
  }

  return { title, text, author }
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message.action === 'extractInstagram') {
    try {
      sendResponse({ success: true, ...extractInstagramContent() })
    } catch (error) {
      sendResponse({
        error: error instanceof Error
          ? error.message
          : 'Could not read Instagram content.',
      })
    }
    return false
  }

  if (message.action === 'armInstagramPlayback') {
    const video = document.querySelector('video')
    if (!video) {
      sendResponse({ error: 'No Reel video element was found.' })
      return false
    }

    if (video.dataset.dachukoEndListener !== 'true') {
      video.dataset.dachukoEndListener = 'true'
      video.addEventListener('ended', () => {
        delete video.dataset.dachukoEndListener
        chrome.runtime.sendMessage({ action: 'instagramVideoEnded' })
      }, { once: true })
    }

    sendResponse({ armed: true, paused: video.paused })
    return false
  }

  return false
})
