import RecentPoster from "../components/recent-poster";
import WorkspaceHeader from "../components/workspace-header";
export const metadata = { title: "Dashboard · PosterAI" };
export default function Dashboard() {
  return (
    <main className="workspace">
      <WorkspaceHeader active="dashboard" />
      <div className="wrap body narrow">
        <section className="stack">
          <h1>Dashboard</h1>
          <RecentPoster dashboard />
        </section>
      </div>
    </main>
  );
}
