import WorkspaceHeader from "./components/workspace-header";
import Wizard from "./posters/wizard";
import "./posters/posters.css";
export default function Home() {
  return (
    <main className="workspace poster">
      <WorkspaceHeader active="create" />
      <div className="wrap body">
        <Wizard />
      </div>
    </main>
  );
}
