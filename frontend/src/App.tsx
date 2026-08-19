import { BrowserRouter, Routes, Route, NavLink } from "react-router-dom";
import DashboardPage from "./pages/DashboardPage";
import SchemaExplorerPage from "./pages/SchemaExplorerPage";
import PipelinesPage from "./pages/PipelinesPage";
import DataQualityPage from "./pages/DataQualityPage";
import AIAnalyticsPage from "./pages/AIAnalyticsPage";
import SQLPage from "./pages/SQLPage";
import KnowledgePage from "./pages/KnowledgePage";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: "📊" },
  { to: "/analytics", label: "AI Analytics", icon: "🤖" },
  { to: "/schema", label: "Schema Explorer", icon: "🗂️" },
  { to: "/pipelines", label: "Pipelines", icon: "🔧" },
  { to: "/quality", label: "Data Quality", icon: "✅" },
  { to: "/sql", label: "SQL", icon: "🧮" },
  { to: "/knowledge", label: "Knowledge / RAG", icon: "📚" },
];

export default function App() {
  return (
    <BrowserRouter>
      <div className="flex min-h-screen bg-slate-950">
        <aside className="w-64 shrink-0 border-r border-slate-800 bg-slate-900/50 p-4">
          <div className="mb-8 px-2">
            <h1 className="text-lg font-bold text-white">AIDE</h1>
            <p className="text-xs text-slate-400">Autonomous Intelligent Data Engineer</p>
          </div>
          <nav className="space-y-1">
            {NAV_ITEMS.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition ${
                    isActive
                      ? "bg-brand-500/20 text-brand-400"
                      : "text-slate-400 hover:bg-slate-800 hover:text-slate-200"
                  }`
                }
              >
                <span>{item.icon}</span>
                {item.label}
              </NavLink>
            ))}
          </nav>
        </aside>
        <main className="flex-1 overflow-y-auto">
          <Routes>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/analytics" element={<AIAnalyticsPage />} />
            <Route path="/schema" element={<SchemaExplorerPage />} />
            <Route path="/pipelines" element={<PipelinesPage />} />
            <Route path="/quality" element={<DataQualityPage />} />
            <Route path="/sql" element={<SQLPage />} />
            <Route path="/knowledge" element={<KnowledgePage />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  );
}
