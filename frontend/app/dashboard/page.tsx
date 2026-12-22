import Link from "next/link";
import WorkspaceHeader from "../components/workspace-header";
export const metadata = { title: "Dashboard · PosterAI" };
export default function Dashboard() {
  return (
    <main className="workspace">
      <WorkspaceHeader active="dashboard" />
      <div className="wrap body narrow">
        <section className="stack">
          <h1>Dashboard</h1>
          <p>
            Your dashboard is empty. Create and download posters from the
            Workspace. Posters are not saved after your session.
          </p>
          <Link href="/">Open Workspace →</Link>
        </section>
      </div>
    </main>
  );
}
