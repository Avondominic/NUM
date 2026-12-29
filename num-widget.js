// Num — iPhone home-screen widget, for the free Scriptable app.
// Shows the last snap someone sent you. Paste this whole script into Scriptable,
// run it once inside the app to sign in, then add a Scriptable widget to your
// home screen and choose this script.

const SUPABASE_URL = 'https://xhamziklxfhbjjnnulkd.supabase.co'
const ANON_KEY = 'sb_publishable_Q9d7Kq6URg4gnkUe0EDdFg_Wz9YMlgc'
const OPEN_URL = 'https://avondominic.github.io/NUM/'

const SESSION_KEY = 'num_session'
const REFRESH_MINUTES = 15

// --- Signing in --------------------------------------------------------------

function api(path, extra = {}) {
  const request = new Request(SUPABASE_URL + path)
  request.timeoutInterval = 20
  request.headers = { apikey: ANON_KEY, 'Content-Type': 'application/json', ...extra }
  return request
}

async function tokenRequest(grant, body) {
  const request = api('/auth/v1/token?grant_type=' + grant)
  request.method = 'POST'
  request.body = JSON.stringify(body)
  const reply = await request.loadJSON()
  return { ok: request.response.statusCode === 200, reply }
}

function keep(reply) {
  const session = {
    refresh: reply.refresh_token,
    access: reply.access_token,
    // A minute early, so a token is never used in its last seconds.
    expires: Date.now() + (reply.expires_in - 60) * 1000,
    uid: reply.user.id
  }
  Keychain.set(SESSION_KEY, JSON.stringify(session))
  return session
}

function savedSession() {
  if (!Keychain.contains(SESSION_KEY)) return null
  try {
    return JSON.parse(Keychain.get(SESSION_KEY))
  } catch (_) {
    return null
  }
}

/** A working session, or null when signed out. Throws only when offline. */
async function currentSession() {
  const saved = savedSession()
  if (!saved) return null
  if (Date.now() < saved.expires) return saved

  const { ok, reply } = await tokenRequest('refresh_token', { refresh_token: saved.refresh })
  if (ok) return keep(reply)

  // The server answered and said no: signed out for real (password changed,
  // account removed). Not the same as having no signal.
  Keychain.remove(SESSION_KEY)
  return null
}

async function signInWithPrompt() {
  const alert = new Alert()
  alert.title = 'Sign in to Num'
  alert.message = 'Use the email and password you set on the Num phone page.'
  alert.addTextField('email', '')
  alert.addSecureTextField('password', '')
  alert.addAction('Sign in')
  alert.addCancelAction('Cancel')
  if ((await alert.presentAlert()) === -1) return null

  const email = alert.textFieldValue(0).trim().toLowerCase()
  const password = alert.textFieldValue(1)
  // The password is sent once and never saved — only the session it returns.
  const { ok, reply } = await tokenRequest('password', { email, password })
  if (!ok) {
    const failed = new Alert()
    failed.title = 'Could not sign in'
    failed.message = reply.error_description || reply.msg || 'Check your email and password.'
    failed.addAction('OK')
    await failed.presentAlert()
    return null
  }
  return keep(reply)
}

// --- Getting the latest snap -------------------------------------------------

const files = FileManager.local()
const IMAGE_FILE = files.joinPath(files.documentsDirectory(), 'num-latest.png')
const INFO_FILE = files.joinPath(files.documentsDirectory(), 'num-latest.json')

async function getJSON(path, session) {
  const request = api(path, { Authorization: 'Bearer ' + session.access })
  const reply = await request.loadJSON()
  if (request.response.statusCode !== 200) throw new Error('server said ' + request.response.statusCode)
  return reply
}

function remembered() {
  if (!files.fileExists(IMAGE_FILE) || !files.fileExists(INFO_FILE)) return null
  try {
    const info = JSON.parse(files.readString(INFO_FILE))
    const image = files.readImage(IMAGE_FILE)
    return image ? { info, image } : null
  } catch (_) {
    return null
  }
}

/**
 * The snap chosen on the phone page, if nothing newer than `newest` has arrived
 * since it was chosen. Otherwise null.
 */
async function keptSnap(session, newest) {
  const user = await getJSON('/auth/v1/user', session)
  const display = user.user_metadata && user.user_metadata.display
  if (!display || display.newest !== newest || display.id === newest) return null
  const rows = await getJSON(
    '/rest/v1/snaps?select=id,sender_id,created_at,image_path&recipient_id=eq.' +
      session.uid +
      '&image_path=not.is.null&id=eq.' +
      encodeURIComponent(display.id),
    session
  )
  return rows.length > 0 ? rows[0] : null
}

/** { info, image } for the snap to display, or null when there is none. */
async function latestSnap(session) {
  const rows = await getJSON(
    '/rest/v1/snaps?select=id,sender_id,created_at,image_path&recipient_id=eq.' +
      session.uid +
      '&image_path=not.is.null&order=created_at.desc&limit=1',
    session
  )
  if (rows.length === 0) return null

  const row = (await keptSnap(session, rows[0].id)) || rows[0]
  const have = remembered()
  if (have && have.info.id === row.id) return have

  const people = await getJSON(
    '/rest/v1/profiles?select=display_name&id=eq.' + row.sender_id,
    session
  )
  const path = row.image_path.split('/').map(encodeURIComponent).join('/')
  const picture = api('/storage/v1/object/authenticated/snaps/' + path, {
    Authorization: 'Bearer ' + session.access
  })
  const image = await picture.loadImage()
  if (picture.response.statusCode !== 200) throw new Error('image said ' + picture.response.statusCode)

  const info = {
    id: row.id,
    from: people.length > 0 ? people[0].display_name : 'a friend',
    at: new Date(row.created_at).getTime()
  }
  files.writeImage(IMAGE_FILE, image)
  files.writeString(INFO_FILE, JSON.stringify(info))
  return { info, image }
}

// --- Drawing the widget ------------------------------------------------------

function ago(time) {
  const minutes = Math.max(0, Math.round((Date.now() - time) / 60000))
  if (minutes < 1) return 'just now'
  if (minutes < 60) return minutes + 'm ago'
  const hours = Math.round(minutes / 60)
  if (hours < 24) return hours + 'h ago'
  return Math.round(hours / 24) + 'd ago'
}

/** Widths and heights in pixels, matching each widget's shape. */
function tileSize(family) {
  if (family === 'medium') return new Size(760, 360)
  if (family === 'large') return new Size(760, 800)
  return new Size(360, 360)
}

/** The snap filling the tile, with the sender's name over a soft dark fade. */
function drawTile(snap, family) {
  const size = tileSize(family)
  const canvas = new DrawContext()
  canvas.size = size
  canvas.opaque = true
  canvas.respectScreenScale = false

  canvas.setFillColor(new Color('#050506'))
  canvas.fillRect(new Rect(0, 0, size.width, size.height))

  // Fill the tile and crop the overflow, like the app does.
  const scale = Math.max(size.width / snap.image.size.width, size.height / snap.image.size.height)
  const w = snap.image.size.width * scale
  const h = snap.image.size.height * scale
  canvas.drawImageInRect(snap.image, new Rect((size.width - w) / 2, (size.height - h) / 2, w, h))

  const fadeHeight = size.height * 0.4
  const bands = 20
  for (let i = 0; i < bands; i++) {
    canvas.setFillColor(new Color('#000000', 0.7 * Math.pow((i + 1) / bands, 1.5)))
    canvas.fillRect(new Rect(0, size.height - fadeHeight + (fadeHeight / bands) * i, size.width, fadeHeight / bands + 1))
  }

  const pad = size.width * 0.06
  const big = Math.round(size.height * (family === 'small' ? 0.085 : 0.075))
  canvas.setTextAlignedLeft()
  canvas.setTextColor(new Color('#d7d9da'))
  canvas.setFont(Font.boldSystemFont(big))
  canvas.drawTextInRect(snap.info.from, new Rect(pad, size.height - pad - big * 2.3, size.width - pad * 2, big * 1.3))
  canvas.setTextColor(new Color('#8ccbff'))
  canvas.setFont(Font.systemFont(Math.round(big * 0.7)))
  canvas.drawTextInRect(ago(snap.info.at), new Rect(pad, size.height - pad - big * 1.0, size.width - pad * 2, big))
  return canvas.getImage()
}

function messageWidget(text) {
  const widget = new ListWidget()
  widget.backgroundColor = new Color('#050506')
  widget.setPadding(14, 14, 14, 14)
  widget.addSpacer(null)
  const line = widget.addText(text)
  line.textColor = new Color('#6a7075')
  line.font = Font.systemFont(13)
  line.centerAlignText()
  widget.addSpacer(null)
  widget.url = OPEN_URL
  return widget
}

async function buildWidget(family) {
  let session
  try {
    session = await currentSession()
  } catch (_) {
    // No signal. Fall through to whatever was shown last.
    const have = remembered()
    return have ? snapWidget(have, family) : messageWidget('no connection')
  }
  if (!session) return messageWidget('open this script in Scriptable to sign in')

  let snap
  try {
    snap = await latestSnap(session)
  } catch (_) {
    snap = remembered()
    if (!snap) return messageWidget('could not load your snap')
  }
  return snap ? snapWidget(snap, family) : messageWidget('no snaps yet')
}

function snapWidget(snap, family) {
  const widget = new ListWidget()
  widget.backgroundImage = drawTile(snap, family)
  widget.url = OPEN_URL
  widget.refreshAfterDate = new Date(Date.now() + REFRESH_MINUTES * 60 * 1000)
  return widget
}

// --- Running -----------------------------------------------------------------

async function main() {
  if (config.runsInWidget) {
    Script.setWidget(await buildWidget(config.widgetFamily || 'small'))
    Script.complete()
    return
  }

  // Opened inside the Scriptable app: set up, or manage.
  let session = null
  try {
    session = await currentSession()
  } catch (_) {
    // Offline: treat as signed in, since a saved session still exists.
    session = savedSession()
  }

  if (!session) {
    session = await signInWithPrompt()
    if (!session) return
  } else {
    const menu = new Alert()
    menu.title = 'Num'
    menu.message = 'You are signed in.'
    menu.addAction('Preview widget')
    menu.addDestructiveAction('Sign out')
    menu.addCancelAction('Close')
    const choice = await menu.presentAlert()
    if (choice === 1) {
      Keychain.remove(SESSION_KEY)
      if (files.fileExists(IMAGE_FILE)) files.remove(IMAGE_FILE)
      if (files.fileExists(INFO_FILE)) files.remove(INFO_FILE)
      return
    }
    if (choice !== 0) return
  }

  const preview = await buildWidget('medium')
  await preview.presentMedium()
}

await main()
