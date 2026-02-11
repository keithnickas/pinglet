export default async function JobsPage({ searchParams }: { searchParams?: Record<string, string | string[] | undefined> }) {
  const base = process.env.NEXT_PUBLIC_PINGLET_API ?? "http://localhost:8000";
  const params = new URLSearchParams(await searchParams as any);
  const fetchUrl = `${base}/jobs${params.toString() ? `?${params.toString()}` : ""}`;

  const res = await fetch(fetchUrl, { cache: "no-store" });
  const jobs = await res.json();

  return (
    <main className="p-6 space-y-4">
      <h1 className="text-2xl font-semibold">Pinglet — Recommended Jobs</h1>

      <div className="space-y-3">
        {jobs.sort((a: any, b: any) => (b.score ?? 0) - (a.score ?? 0)).map((j: any) => (
          <div key={j.url} className="rounded-xl border p-4">
            <div className="flex items-start justify-between gap-4">
              <div>
                <div className="font-medium">{j.company} — {j.title}</div>
                <div className="text-sm opacity-80">{j.location} • {j.source.charAt(0).toUpperCase() + j.source.slice(1)}</div>
                {j.rationale && <div className="text-sm mt-2">Why: {j.rationale}</div>}
              </div>
              <div className="text-right text-sm">
                <div className="font-semibold">{((j.score ?? 0) * 100).toFixed(2)}%</div>
                <div className="opacity-70">Salary Range: {j.salary_note ?? "unknown"}</div>
              </div>
            </div>

            <div className="mt-3">
              <a className="underline" href={j.url} target="_blank" rel="noreferrer">
                Open posting
              </a>
            </div>
          </div>
        ))}
      </div>
    </main>
  );
}
