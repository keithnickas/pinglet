import HasApplied from "@/components/jobs";

export default async function JobsPage({ searchParams }: Pick<PageProps<'/'>, 'searchParams'>) {
  const base = process.env.NEXT_PUBLIC_PINGLET_API ?? "http://localhost:8000";
  const waitForParams = await searchParams;
  const params = new URLSearchParams();

  if (waitForParams) {
    for (const [key, value] of Object.entries(waitForParams)) {
      if (typeof value === "undefined") continue;
      if (Array.isArray(value)) {
        for (const v of value) {
          params.append(key, v);
        }
      } else {
        params.append(key, value);
      }
    }
  }

  const fetchUrl = `${base}/jobs${params.toString() ? `?${params.toString()}` : ""}`;
  const res = await fetch(fetchUrl, { cache: "no-store" });
  const jobs = await res.json();


  return (
    <main className="p-6 space-y-4">
      <h1 className="text-2xl font-semibold">Pinglet — Recommended Jobs</h1>
      <div className="space-y-3">
        <HasApplied jobs={jobs} baseUrl={base} />
      </div>
    </main>
  );
}
