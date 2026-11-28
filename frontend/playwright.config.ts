import {defineConfig} from '@playwright/test'
export default defineConfig({
  testDir:'./tests', timeout:90000, workers:1,
  use:{baseURL:process.env.EVENTFLOW_CONSOLE || 'http://localhost:5173',
    launchOptions:{executablePath:process.env.EVENTFLOW_BROWSER}, trace:'retain-on-failure'},
})
