"use client";

import { useState } from "react";
import { Button } from "./ui/button";

type Job = {
    id: number
    status: string
    is_saved?: boolean
    has_applied?: boolean
    source: string
    company: string
    title: string
    url: string
    location: string
    description?: string
    posted_at?: string
    score?: number
    apply?: boolean
    salary_note?: string
    rationale?: string
    scoring_mode?: string
    model?: string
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

export default function Jobs({ jobs, baseUrl }: { jobs: JobData, baseUrl: string }) {
  const [jobsState, setJobsState] = useState<JobData>(jobs);

  const jobElements = jobsState.sort((a: any, b: any) => (b.score ?? 0) - (a.score ?? 0)).map((job: Job) => {
      const { id, company, description, title, location, source, rationale, salary_note, url, score: jobScore, status, is_saved, has_applied } = job;
      const applied_url = `${baseUrl}/jobs/${id}`;
      const score = ((jobScore ?? 0) * 100).toFixed(2);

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
          <div key={url} className="rounded-xl border p-4">
            <div className="flex items-start justify-between gap-4">
              <div className="max-w-5xl">
                <div className="font-medium">{company} — {title}</div>
                <div className="text-sm opacity-80">{location} • {source.charAt(0).toUpperCase() + source.slice(1)}</div>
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
            {description && <div className="mt-2 text-sm max-w-5xl max-h-60 overflow-scroll">{<span dangerouslySetInnerHTML={{ __html: description }} />}</div>}
            <div className="mt-3">
              <a className="underline" href={url} target="_blank" rel="noreferrer">
                Open posting
              </a>
              <a href={`${baseUrl}/jobs/export?ids=${id}`} className="ml-4 underline">
                <Button className="ml-4">Export for AI</Button>
              </a>
            </div>
          </div>
        );
      }
    );
  return <>{jobElements}</>;

}