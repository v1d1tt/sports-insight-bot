import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'
import { mockApi } from './mock-api.ts'

// What a search engine or a link preview reads. The request fixture runs no
// JavaScript, so these tests see the HTML as it is served.

const SITE = 'https://sports-insight-bot.vercel.app'

test('the served HTML has a title, a description, Open Graph tags and real text', async ({ request }) => {
  const html = await (await request.get('/')).text()

  expect(html).toContain('<title>Sports Insight Bot: cricket analysis and field placements</title>')
  expect(html).toMatch(/<meta\s+name="description"\s+content="[^"]{70,160}"/)
  for (const property of ['og:type', 'og:site_name', 'og:title', 'og:description', 'og:image:alt']) {
    expect(html).toMatch(new RegExp(`<meta\\s+property="${property}"\\s+content="[^"]+"`))
  }
  expect(html).toContain(`<meta property="og:url" content="${SITE}/" />`)
  expect(html).toContain(`<meta property="og:image" content="${SITE}/og.png" />`)
  expect(html).toContain(`<link rel="canonical" href="${SITE}/" />`)
  expect(html).not.toContain('noindex')
  expect(html).toContain('<meta name="google-site-verification"')
  expect(html).toMatch(/<h1[^>]*>Sports Insight Bot<\/h1>/)
  expect(html).toContain('A cricket-first sports analyst you chat with.')
})

test('the Open Graph image is served', async ({ request }) => {
  const image = await request.get('/og.png')

  expect(image.headers()['content-type']).toBe('image/png')
})

test('robots.txt blocks nothing and names the sitemap', async ({ request }) => {
  const robots = await request.get('/robots.txt')

  expect(robots.headers()['content-type']).toContain('text/plain')
  const text = await robots.text()
  expect(text).toContain('User-agent: *')
  expect(text).not.toContain('Disallow')
  expect(text).toContain(`Sitemap: ${SITE}/sitemap.xml`)
})

test('sitemap.xml lists only the public page', async ({ request }) => {
  const sitemap = await request.get('/sitemap.xml')

  expect(sitemap.headers()['content-type']).toContain('xml')
  const urls = [...(await sitemap.text()).matchAll(/<loc>(.*?)<\/loc>/g)].map((match) => match[1])
  expect(urls).toEqual([`${SITE}/`])
})

test('the page works under the Content-Security-Policy in vercel.json', async ({ page }) => {
  const config = JSON.parse(readFileSync(new URL('../../vercel.json', import.meta.url), 'utf8'))
  const csp = config.headers[0].headers.find(
    (header: { key: string }) => header.key === 'Content-Security-Policy',
  ).value
  const violations: string[] = []
  page.on('console', (message) => {
    if (message.text().includes('Content Security Policy')) violations.push(message.text())
  })
  await mockApi(page)
  await page.route(/\/$/, async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, headers: { ...response.headers(), 'content-security-policy': csp } })
  })

  await page.goto('/')

  await expect(page.getByRole('textbox', { name: 'Message' })).toBeVisible()
  await expect(page.getByText('No Chats yet.')).toBeVisible()
  expect(violations).toEqual([])
})
