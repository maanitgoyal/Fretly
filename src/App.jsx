import { Routes, Route } from 'react-router-dom'
import LandingPage    from './pages/LandingPage'
import ProcessingPage from './pages/ProcessingPage'
import StemsPage      from './pages/StemsPage'
import ResultsPage    from './pages/ResultsPage'

// Minimal nav bar, logo only, keeps focus on the content
function NavBar() {
  return (
    <header className="fixed top-0 z-50 w-full border-b border-zinc-800/60 bg-zinc-950/80 backdrop-blur-md">
      <div className="mx-auto flex max-w-6xl items-center px-6 py-4">
        <a href="/" className="flex items-center gap-2 select-none">
          <span className="text-lg font-bold tracking-tight">
            <span className="text-orange-400">F</span>retly
          </span>
        </a>
      </div>
    </header>
  )
}

export default function App() {
  return (
    <div className="min-h-screen">
      <NavBar />
      <main className="pt-16">
        <Routes>
          <Route path="/"                     element={<LandingPage />} />
          <Route path="/processing/:jobId"    element={<ProcessingPage />} />
          <Route path="/stems/:jobId"         element={<StemsPage />} />
          <Route path="/results/:jobId"       element={<ResultsPage />} />
        </Routes>
      </main>
    </div>
  )
}
