import { notFound } from "next/navigation";
import Project from "../project";
export const metadata = { title: "Workspace · PosterAI" };
export default async function Page({
  params,
  searchParams,
}: {
  params: Promise<{ project: string }>;
  searchParams: Promise<{ business?: string }>;
}) {
  const { project } = await params;
  if (project !== "new" && !/^[1-9][0-9]{0,9}$/.test(project)) notFound();
  return (
    <Project
      key={project}
      id={project === "new" ? 0 : Number(project)}
      initial={Number((await searchParams).business)}
    />
  );
}
