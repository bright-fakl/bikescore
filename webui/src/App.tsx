import { BrowserRouter, Routes, Route } from 'react-router-dom'
import CityList from './pages/CityList'
import CityOverview from './pages/CityOverview'
import RunDetail from './pages/RunDetail'
import RunComparison from './pages/RunComparison'
import CityConfigEditor from './pages/CityConfigEditor'
import ScenarioLibrary from './pages/ScenarioLibrary'
import ScenarioDetail from './pages/ScenarioDetail'
import DatasetBrowser from './pages/DatasetBrowser'
import ValidationView from './pages/ValidationView'
import PbfManager from './pages/PbfManager'
import DestinationCatalogBrowser from './pages/DestinationCatalogBrowser'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<CityList />} />
        <Route path="/_/osm-cache" element={<PbfManager />} />
        <Route path="/_/destinations" element={<DestinationCatalogBrowser />} />
        <Route path="/_/scenarios" element={<ScenarioLibrary />} />
        <Route path="/_/scenarios/:name" element={<ScenarioDetail />} />
        <Route path="/:slug" element={<CityOverview />} />
        <Route path="/:slug/runs/:runId" element={<RunDetail />} />
        <Route path="/:slug/compare" element={<RunComparison />} />
        <Route path="/:slug/config" element={<CityConfigEditor />} />
        <Route path="/:slug/datasets" element={<DatasetBrowser />} />
        <Route path="/:slug/validate/:stage" element={<ValidationView />} />
      </Routes>
    </BrowserRouter>
  )
}
