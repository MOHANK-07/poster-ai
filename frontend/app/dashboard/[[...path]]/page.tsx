import { notFound } from "next/navigation";
import Dashboard from "../dashboard";
export const metadata = { title: "Dashboard · PosterAI" };
export default async function Page({
  params,
}: {
  params: Promise<{ path?: string[] }>;
}) {
  const { path = [] } = await params;
  if (path.length > 1 || (path.length && !/^[1-9]\d{0,9}$/.test(path[0])))
    notFound();
  return <Dashboard key={path[0] || "home"} id={Number(path[0] || 0)} />;
}
