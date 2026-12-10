import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import { setupTelegram } from './tg'
import { ToastProvider } from './ui'
import './styles.css'

setupTelegram()

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <ToastProvider>
      <App />
    </ToastProvider>
  </React.StrictMode>,
)
