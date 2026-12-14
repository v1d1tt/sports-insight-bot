import { expect, type Page, test } from '@playwright/test'
import { mockApi, ok, type SseStep, sseBody, startSseServer } from './mock-api.ts'

// The bad-network cases. The numbers match docs/testing/bad-network.md.

const box = (page: Page) => page.getByRole('textbox', { name: 'Message' })
const messages = (page: Page) => page.getByRole('log', { name: 'Messages' }).getByRole('article')
const chatList = (page: Page) => page.getByRole('navigation', { name: 'Chats' })
const retry = (page: Page) => page.getByRole('button', { name: 'Retry' })

async function send(page: Page, text: string) {
  await box(page).fill(text)
  await page.getByRole('button', { name: 'Send' }).click()
}

const reply = (steps: SseStep[]) => ({ contentType: 'text/event-stream', body: sseBody(steps) })

test('case 1: no connection while sending keeps the Message, and Retry sends it', async ({ page, context }) => {
  await mockApi(page)
  await page.goto('/')
  // Without the mocks, the request goes to the network, which is off.
  await page.unroute('**/api/chat')
  await page.unroute('**/api/**')
  await context.setOffline(true)

  await send(page, 'Who opens the bowling?')

  await expect(page.getByRole('alert')).toContainText('Could not reach the Analyst.')
  await expect(messages(page)).toHaveText([/Who opens the bowling\?/])
  // Mock first, then go online: the request can never reach a real API.
  await page.route('**/api/chat', (route) => route.fulfill(reply(ok('The left-arm quick.'))))
  await context.setOffline(false)
  await retry(page).click()
  await expect(messages(page)).toHaveText([/Who opens the bowling\?/, /The left-arm quick\./])
})

test('case 1: a connection cut mid-reply shows Retry, and one reply is kept', async ({ page }) => {
  await mockApi(page)
  const server = await startSseServer([
    { event: 'text', data: { text: 'Bring third man ' } },
    { event: 'drop', data: {}, delayMs: 300 },
  ])
  await page.route('**/api/chat', (route) => route.continue({ url: server.url }))
  await page.goto('/')

  await send(page, 'Field for the death overs?')

  await expect(page.getByRole('alert')).toContainText('The connection dropped')
  await expect(messages(page).last()).toContainText('Bring third man')
  await page.route('**/api/chat', (route) => route.fulfill(reply(ok('Bring third man up.'))))
  await retry(page).click()
  await expect(messages(page)).toHaveText([/Field for the death overs\?/, /Bring third man up\./])
  await server.close()
})

test('case 1: after a reload, a Message with no reply can still be retried', async ({ page }) => {
  await mockApi(page)
  await page.route('**/api/chat', (route) => route.abort('internetdisconnected'))
  await page.goto('/')
  await send(page, 'Is this pitch turning?')
  await expect(page.getByRole('alert')).toContainText('Could not reach the Analyst.')

  await page.reload()
  await chatList(page).getByRole('button', { name: 'Is this pitch turning?', exact: true }).click()

  await expect(page.getByText('This Message has no reply yet.')).toBeVisible()
  await page.route('**/api/chat', (route) => route.fulfill(reply(ok('Yes, from day three.'))))
  await retry(page).click()
  await expect(messages(page)).toHaveText([/Is this pitch turning\?/, /Yes, from day three\./])
  await expect(page.getByText('This Message has no reply yet.')).toHaveCount(0)
})

test('case 2: on a slow network the page shape shows before the script arrives', async ({ page }) => {
  await mockApi(page)
  let release!: () => void
  const slow = new Promise<void>((resolve) => (release = resolve))
  await page.route('**/assets/*.js', async (route) => {
    await slow
    await route.continue()
  })

  await page.goto('/', { waitUntil: 'commit' })

  await expect(page.getByRole('heading', { name: 'Sports Insight Bot' })).toBeVisible()
  await expect(page.getByText('Ask about a match, a field or a player.')).toBeVisible()
  await expect(page.getByText('Loading…')).toBeVisible()
  await expect(page.getByRole('link', { name: 'Reload' })).toBeHidden()

  release()
  await expect(box(page)).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Sports Insight Bot' })).toHaveCount(1)
  await expect(page.getByText('Loading…')).toHaveCount(0)
})

test('case 2: if the script never arrives, the page offers a reload', async ({ page }) => {
  await page.route('**/assets/*.js', (route) => route.abort())

  await page.goto('/')

  const reload = page.getByRole('link', { name: 'Reload' })
  await expect(reload).toBeHidden()
  // Jump past the wait instead of sitting through it.
  await page.evaluate(() => document.getAnimations().forEach((animation) => animation.finish()))
  await expect(reload).toBeVisible()
  await expect(reload).toHaveAttribute('href', '/')
})

test('case 3: a sign-in page sent with 200 is not read as a reply', async ({ page }) => {
  await mockApi(page)
  await page.route('**/api/chat', (route) =>
    route.fulfill({ status: 200, contentType: 'text/html', body: '<h1>Hotel Wi-Fi: please sign in</h1>' }),
  )
  await page.goto('/')

  await send(page, 'Who is the best finisher?')

  await expect(page.getByRole('alert')).toContainText('Your network may need you to sign in first.')
  await expect(messages(page)).toHaveText([/Who is the best finisher\?/])
  await page.route('**/api/chat', (route) => route.fulfill(reply(ok('Dhoni, over many years.'))))
  await retry(page).click()
  await expect(messages(page).last()).toContainText('Dhoni, over many years.')
})

test('case 4: a slow reply shows progress, times out, and can be retried', async ({ page }) => {
  await page.clock.install()
  await mockApi(page)
  await page.route('**/api/chat', () => {}) // never answered
  await page.goto('/')

  const asked = page.waitForRequest('**/api/chat')
  await send(page, 'Plan against a left-hander?')
  await asked // the time limit starts with the request

  await expect(page.getByRole('button', { name: 'Stop' })).toBeVisible()
  await page.clock.fastForward('00:30')
  await expect(page.getByText('Analyst is thinking…')).toBeVisible()
  await page.clock.fastForward('00:20')
  await expect(page.getByRole('alert')).toContainText('The Analyst took too long to answer.')
  await expect(page.getByRole('button', { name: 'Send' })).toBeVisible()
  await page.route('**/api/chat', (route) => route.fulfill(reply(ok('Go around the wicket.'))))
  await retry(page).click()
  await expect(messages(page).last()).toContainText('Go around the wicket.')
})

test('case 4: Stop cancels a slow request, and it can be asked again', async ({ page }) => {
  await mockApi(page)
  await page.route('**/api/chat', () => {})
  await page.goto('/')
  await send(page, 'Plan against a left-hander?')

  await page.getByRole('button', { name: 'Stop' }).click()

  await expect(page.getByText('Analyst is thinking…')).toHaveCount(0)
  await expect(page.getByRole('alert')).toHaveCount(0)
  await expect(page.getByText('This Message has no reply yet.')).toBeVisible()
  await page.route('**/api/chat', (route) => route.fulfill(reply(ok('Go around the wicket.'))))
  await retry(page).click()
  await expect(messages(page).last()).toContainText('Go around the wicket.')
})

test('case 5: with the model provider down, the rest of the app still works', async ({ page }) => {
  await mockApi(page, [
    ok('Two slips and a gully.'),
    [
      {
        event: 'error',
        data: {
          code: 'model_unavailable',
          message: 'The Analyst could not answer just now. Please try again.',
          retryable: true,
        },
      },
    ],
  ])
  await page.goto('/')
  await send(page, 'Field for the first over?')
  await expect(messages(page).last()).toContainText('Two slips and a gully.')
  await page.getByRole('button', { name: 'New Chat', exact: true }).click()

  await send(page, 'And for the last over?')

  await expect(page.getByRole('alert')).toContainText('The Analyst could not answer just now.')
  await expect(retry(page)).toBeVisible()
  // Saved Chats and the Board need no server.
  await chatList(page).getByRole('button', { name: 'Field for the first over?', exact: true }).click()
  await expect(messages(page).last()).toContainText('Two slips and a gully.')
  await page.getByRole('button', { name: 'Add a Wagon wheel' }).click()
  await expect(messages(page)).toHaveCount(3)
})

test('case 6: Retry after a lost reply leaves one Message and one reply', async ({ page }) => {
  await mockApi(page)
  let requests = 0
  await page.route('**/api/chat', (route) => {
    requests++
    return requests === 1 ? route.abort('connectionreset') : route.fulfill(reply(ok('Yorkers.')))
  })
  await page.goto('/')
  await send(page, 'Best ball at the death?')

  await retry(page).dblclick()

  await expect(messages(page).last()).toContainText('Yorkers.')
  await page.reload()
  await chatList(page).getByRole('button', { name: 'Best ball at the death?', exact: true }).click()
  await expect(messages(page)).toHaveText([/Best ball at the death\?/, /Yorkers\./])
  expect(requests).toBe(2)
})

for (const status of [500, 502, 504]) {
  test(`case 9: HTTP ${status} shows a message, never a blank screen`, async ({ page }) => {
    await mockApi(page)
    await page.route('**/api/chat', (route) =>
      route.fulfill({ status, contentType: 'text/html', body: '<h1>Server error</h1>' }),
    )
    await page.goto('/')

    await send(page, 'Who wins the toss more?')

    await expect(page.getByRole('alert')).toContainText('The Analyst could not answer just now.')
    await expect(retry(page)).toBeVisible()
    await expect(messages(page)).toHaveText([/Who wins the toss more\?/])
    await expect(box(page)).toBeEditable()
  })
}

test('case 10: opening a Chat deleted in another tab says so and offers a way on', async ({ page, context }) => {
  await mockApi(page, [ok('Deep square.')])
  await page.goto('/')
  await send(page, 'Where for the sweep?')
  await expect(messages(page).last()).toContainText('Deep square.')
  const other = await context.newPage()
  await mockApi(other)
  await other.goto('/')
  other.once('dialog', (dialog) => dialog.accept())
  await chatList(other).getByRole('button', { name: 'Delete Where for the sweep?', exact: true }).click()
  await expect(chatList(other).getByText('No Chats yet.')).toBeVisible()

  await page.getByRole('button', { name: 'New Chat', exact: true }).click()
  await chatList(page).getByRole('button', { name: 'Where for the sweep?', exact: true }).click()

  await expect(page.getByRole('alert')).toContainText('That Chat was deleted.')
  await expect(chatList(page).getByText('No Chats yet.')).toBeVisible()
  await expect(page.getByRole('list', { name: 'Example questions' })).toBeVisible()
})
