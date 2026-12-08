import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import MainLayout from './components/Layout/MainLayout'
import Home from './pages/Home'
import CameraMonitor from './pages/CameraMonitor'
import AlarmHistory from './pages/AlarmHistory'
import MessageCenter from './pages/MessageCenter'
import SystemConfig from './pages/SystemConfig'
import ServiceStatus from './pages/ServiceStatus'
import ToolDetection from './pages/ToolDetection/ToolDetection'

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<MainLayout />}>
          <Route index element={<Home />} />
          <Route path="camera" element={<CameraMonitor />} />
          <Route path="alarm" element={<AlarmHistory />} />
          <Route path="message" element={<MessageCenter />} />
          <Route path="system" element={<SystemConfig />} />
          <Route path="service-status" element={<ServiceStatus />} />
          <Route path="tool-detection" element={<ToolDetection />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}

export default App
