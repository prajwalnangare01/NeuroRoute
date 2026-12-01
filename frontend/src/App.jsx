import React from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { ToastProvider } from './context/ToastContext'
import { EvaluationProvider } from './context/EvaluationContext'
import { AppShell } from './components/AppShell'
import OverviewDashboard from './pages/OverviewDashboard'
import AIPlayground from './pages/AIPlayground'
import ModelComparison from './pages/ModelComparison'
import DecisionVisualizer from './pages/DecisionVisualizer'
import RouteVisualizer from './pages/RouteVisualizer'
import QueryHistory from './pages/QueryHistory'
import ModelCatalogue from './pages/ModelCatalogue'
import SettingsPage from './pages/SettingsPage'

export default function App() {
  return (
    <ToastProvider>
      <EvaluationProvider>
        <BrowserRouter>
          <AppShell>
            <Routes>
              <Route path="/" element={<OverviewDashboard />} />
              <Route path="/playground" element={<AIPlayground />} />
              <Route path="/comparison" element={<ModelComparison />} />
              <Route path="/decision-visualizer" element={<DecisionVisualizer />} />
              <Route path="/route-visualizer" element={<RouteVisualizer />} />
              <Route path="/history" element={<QueryHistory />} />
              <Route path="/catalogue" element={<ModelCatalogue />} />
              <Route path="/settings" element={<SettingsPage />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </AppShell>
        </BrowserRouter>
      </EvaluationProvider>
    </ToastProvider>
  )
}
