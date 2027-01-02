import { Link, Route, Routes } from 'react-router'
import icon from './icon.svg'
import DatasetPage from './pages/DatasetPage.tsx'
import HomePage from './pages/HomePage.tsx'
import RunPage from './pages/RunPage.tsx'
import SetupPage from './pages/SetupPage.tsx'

export default function App() {
  return (
    <>
      <header className="border-b border-line">
        <div className="mx-auto flex max-w-5xl items-center px-5 py-4">
          <Link to="/" className="flex items-center gap-2 font-bold no-underline">
            <img src={icon} alt="" className="size-6" />
            AutoInsight AI
          </Link>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-5 pt-10 pb-24">
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/datasets/:id" element={<DatasetPage />} />
          <Route path="/datasets/:id/setup" element={<SetupPage />} />
          <Route path="/runs/:id" element={<RunPage />} />
          <Route path="*" element={<h1>This page does not exist</h1>} />
        </Routes>
      </main>
    </>
  )
}
