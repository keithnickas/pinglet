"use client";

import { useState } from "react";
import { Button } from "./ui/button";
import { Temporal } from "temporal-polyfill";
import { Building, Clock3, Database, MapPin } from "lucide-react";

interface NormalizedData {
    [key: string]: unknown
    location_text?: string
    location_type?: string
}
interface Job {
    id: number
    status: string
    is_saved?: boolean
    has_applied?: boolean
    source: string
    company: string
    title: string
    url: string
    location?: string
    description?: string
    posted_at?: string
    alignment_score?: number
    apply?: boolean
    salary_note?: string
    rationale?: string
    scoring_mode?: string
    model?: string 
    normalized?: NormalizedData
    prompt_version?: string
    salary_min?: number
    salary_max?: number
    salary_currency?: string
    salary_period?: string
}
type JobData = Job[];

type JobFlags = {
    has_applied: boolean | null
    is_saved: boolean | null
}

export default  function Jobs({ jobs, baseUrl }: { jobs: JobData, baseUrl: string }) {
  const [jobsState, setJobsState] = useState<JobData>(jobs);

  const jobElements = jobsState.sort((a: Job, b: Job) => (b.alignment_score ?? 0) - (a.alignment_score ?? 0)).map((job: Job) => {
      const { id, company, description, title, location: loc, source, rationale, salary_note, url, alignment_score, status, is_saved, has_applied, posted_at } = job;
      const applied_url = `${baseUrl}/jobs/${id}`;
      const score = ((alignment_score ?? 0));
      const { location_text: location, location_type } = job?.normalized ?? {};
      const jobLocation = location ?? location ?? loc ?? "unknown";
      console.log("job: ", job);
      const submitApplied = async (has_applied: JobFlags['has_applied'], is_saved: JobFlags['is_saved']): Promise<void> => {
        try {
          const res = await fetch(applied_url, {
            method: "PATCH",
            headers: { "Content-Type": "application/json", "Access-Control-Allow-Origin": "*", accept: "application/json" },
            body: JSON.stringify({ has_applied, is_saved }),
          });
          if (res.ok) {
            // Optionally, you could trigger a re-fetch of the job data here to update the UI
            console.log(`Successfully updated job ${id}`);
            setJobsState((prevJobs) =>
              prevJobs.map((j) =>
                j.id === id
                  ? { ...j, has_applied: has_applied ?? undefined, is_saved: is_saved ?? undefined }
                  : j
              )
            );
          }
        } catch (error) {
          console.error(`Error updating job ${id}:`, error);
        }
      };
      const appliedForm = <Button type="submit" onClick={() => submitApplied(!has_applied, !is_saved)} className="text-red-500" >No</Button>;

      return (
          <div key={url} className="rounded-xl border p-4 flex gap-4 flex-col">
            <div className="flex items-start justify-between gap-4">
              <div className="max-w-5xl flex flex-col gap-4">
                <div className="font-medium">{company} — {title}</div>
                <div className="text-sm opacity-80 flex flex-col gap-2"><span className="inline-flex capitalize gap-2"><Building size={20}/>{location_type}</span><span className="inline-flex gap-2"><MapPin size={20}/>{jobLocation}</span><span className="inline-flex gap-2"><Database size={20}/>{source.charAt(0).toUpperCase() + source.slice(1)}</span> <span className="inline-flex gap-2"><Clock3 size={20}/>{posted_at ? `${Temporal.PlainDateTime.from(posted_at).toPlainDate().toString()}` : "unknown"}</span></div>
                {rationale && <div className="text-sm mt-2">Why: {rationale}</div>}
              </div>
              <div className="text-right text-sm">
                <div className="font-semibold">{score}%</div>
                <div className="opacity-70">Salary Range: {salary_note ?? "unknown"}</div>
                {status && <div className="text-sm mt-1">Status: {status}</div>}
                {is_saved !== undefined && <div className="text-sm mt-1">Saved: {is_saved ? "Yes" : "No"}</div>}
                {has_applied !== undefined && <div className="text-sm mt-1">Applied: {has_applied ? <Button className="text-green-500">Yes</Button> : appliedForm}</div>}
              </div>
            </div>
            {description && <div className="mt-2 text-sm max-w-5xl max-h-60 overflow-scroll whitespace-pre-wrap">{<span dangerouslySetInnerHTML={{ __html: description }} />}</div>}
            <div className="mt-3">
              <a className="underline" href={url} target="_blank" rel="noreferrer">
                <Button className="ml-4">Open posting</Button>
              </a>
              <a href={`${baseUrl}/jobs/export?ids=${id}`} className="ml-4 underline">
                Export for AI
              </a>
            </div>
          </div>
        )});
  return <>{jobElements}</>;

}