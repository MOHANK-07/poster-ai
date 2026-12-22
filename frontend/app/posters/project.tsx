"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import WorkspaceHeader from "../components/workspace-header";
import { ApiError, request } from "../[step]/api";
import { explain, Profile } from "../dashboard/api";
import { Draft, profiles, posters } from "./api";
import Wizard from "./wizard";
import PosterImage from "./poster-image";
import "../dashboard/dashboard.css";
import "./posters.css";

export default function Project({ id }: { id: number }) {
  const [user, setUser] = useState("");
  const [choices, setChoices] = useState<Profile[]>();
  const [item, setItem] = useState<Draft>();
  const [error, setError] = useState("");
  const router = useRouter();
  useEffect(() => {
    let active = true;
    async function load() {
      const identity = await request("me");
      if (active) setUser(identity.username);
      if (id) {
        const data = await posters<Draft>("/" + id);
        if (active) setItem(data);
      } else {
        const list = await profiles();
        if (active) setChoices(list);
      }
    }
    load().catch((e) => {
      if (!active) return;
      if (e instanceof ApiError && e.code === "invalid_session")
        router.replace("/login");
      else setError(explain(e));
    });
    return () => {
      active = false;
    };
  }, [id, router]);
  const business =
    choices?.length === 1 ? choices[0] : choices?.find((p) => p.is_default);
  return (
    <main className="workspace poster">
      <WorkspaceHeader
        active="create"
        user={user}
        dashboard={
          item ? "/dashboard?business=" + item.business_id : "/dashboard"
        }
      />
      <div className="wrap body">
        {error ? (
          <p role="alert">{error}</p>
        ) : item ? (
          <PosterImage draft={item} />
        ) : choices ? (
          business ? (
            <Wizard business={business.id} />
          ) : (
            <section>
              <h1>Set a default business first</h1>
              <Link href="/business">Manage businesses</Link>
            </section>
          )
        ) : (
          <p role="status">Loading workspace…</p>
        )}
      </div>
    </main>
  );
}
