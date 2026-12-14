import { mount } from 'svelte'
import './app.css'
import App from './App.svelte'
import { installTooltips } from './lib/tooltips'

// index.html holds a still copy of the page (shown while this script loads).
// mount() adds to the target, so remove that copy first.
const target = document.getElementById('app')!
target.replaceChildren()
const app = mount(App, { target })

// A fast tooltip on every icon button (hover and keyboard focus).
installTooltips()

// sv-agentation: a dev-only tool to leave notes on the page for the coding agent.
// Vite replaces import.meta.env.DEV with false in production builds, so this
// block and the sv-agentation package are left out of the build.
if (import.meta.env.DEV) {
  const { Agentation } = await import('sv-agentation')
  mount(Agentation, { target: document.body })
}

export default app
