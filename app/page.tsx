import { AppSidebar } from "@/components/app-sidebar"
import { ChartBarInteractive } from "@/components/chartbar-interactive"
import Jobs from "@/components/jobs"
import { SiteHeader } from "@/components/site-header"
import {
  SidebarInset,
  SidebarProvider,
} from "@/components/ui/sidebar"
import JobsPage from "./jobs/page"

export const iframeHeight = "800px"

export const description = "A sidebar with a header and a search form."

export default async function Page(props: PageProps<'/'>) {
  return (
    <div className="[--header-height:calc(--spacing(14))]">
      <SidebarProvider className="flex flex-col">
        <SiteHeader />
        <div className="flex flex-1">
          <AppSidebar />
          <SidebarInset>
            <div className="flex flex-1 flex-col gap-4 p-4">
              <div className="grid auto-rows-min gap-4 md:grid-cols-3">
                <div className="bg-muted/50 aspect-video rounded-xl" />
                <div className="bg-muted/50 aspect-video rounded-xl" />
                <div className="bg-muted/50 aspect-video rounded-xl" />
              </div>
              {/* <ChartBarInteractive /> */}
              <JobsPage searchParams={props?.searchParams} />
            </div>
          </SidebarInset>
        </div>
      </SidebarProvider>
    </div>
  )
}
