import { useEffect, useState } from "react";
import { api, TableSchema } from "../services/api";
import { Card, LoadingSpinner, ErrorBanner, PageHeader } from "../components/ui";

export default function SchemaExplorerPage() {
  const [tables, setTables] = useState<TableSchema[]>([]);
  const [selected, setSelected] = useState<TableSchema | null>(null);
  const [search, setSearch] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.schema()
      .then((r) => {
        const sorted = r.tables.sort((a, b) => a.table_name.localeCompare(b.table_name));
        setTables(sorted);
        setSelected(sorted.find((t) => t.table_name === "store_sales") || sorted[0] || null);
      })
      .catch((e) => setError(String(e)));
  }, []);

  const filtered = tables.filter((t) => t.table_name.includes(search.toLowerCase()));

  if (error) return <div className="p-8"><ErrorBanner message={error} /></div>;
  if (!tables.length) return <div className="p-8"><LoadingSpinner label="Loading schema..." /></div>;

  return (
    <div className="p-8">
      <PageHeader title="Schema Explorer" subtitle={`${tables.length} tables discovered live from the DuckDB catalog`} />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-1">
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search tables..."
            className="mb-3 w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-white placeholder-slate-500 outline-none focus:border-brand-500"
          />
          <div className="max-h-[60vh] space-y-1 overflow-y-auto">
            {filtered.map((t) => (
              <button
                key={t.table_name}
                onClick={() => setSelected(t)}
                className={`block w-full rounded-lg px-3 py-2 text-left text-sm transition ${
                  selected?.table_name === t.table_name
                    ? "bg-brand-500/20 text-brand-400"
                    : "text-slate-300 hover:bg-slate-800"
                }`}
              >
                {t.table_name}
                <span className="ml-2 text-xs text-slate-500">{t.columns.length} cols</span>
              </button>
            ))}
          </div>
        </Card>

        {selected && (
          <Card className="lg:col-span-2">
            <h3 className="text-lg font-semibold text-white">{selected.table_name}</h3>
            <p className="mb-4 text-sm text-slate-400">{selected.description}</p>

            <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Primary Key</p>
            <p className="mb-4 text-sm text-slate-300">
              {selected.primary_key.length ? selected.primary_key.join(", ") : "none defined"}
            </p>

            <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
              Columns ({selected.columns.length})
            </p>
            <div className="mb-4 max-h-64 overflow-y-auto rounded-lg border border-slate-800">
              <table className="w-full text-sm">
                <tbody>
                  {selected.columns.map((c) => (
                    <tr key={c.name} className="border-b border-slate-800 last:border-0">
                      <td className="px-3 py-1.5 text-slate-300">{c.name}</td>
                      <td className="px-3 py-1.5 text-right text-slate-500">{c.type}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
              Foreign Keys ({selected.foreign_keys.length})
            </p>
            <div className="space-y-1">
              {selected.foreign_keys.map((fk, i) => (
                <p key={i} className="text-sm text-slate-400">
                  <span className="text-slate-300">{fk.column}</span> → {fk.references_table}.{fk.references_column}
                </p>
              ))}
              {!selected.foreign_keys.length && <p className="text-sm text-slate-500">none</p>}
            </div>
          </Card>
        )}
      </div>
    </div>
  );
}
