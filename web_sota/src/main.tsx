import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App.tsx'
import { routeApiCallsToBackend } from './lib/api'
import './index.css'

routeApiCallsToBackend()

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)
