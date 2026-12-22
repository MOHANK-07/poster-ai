"use client";
import Link from "next/link";
import { useState } from "react";
import WorkspaceHeader from "../components/workspace-header";
import {
  accept,
  checkImage,
  useVisit,
  type Business,
} from "../components/visit";

const fields = [
  ["name", "Business name", 140],
  ["category", "Category", 140],
  ["branch", "Branch", 140],
  ["phone", "Phone numbers", 254],
  ["email", "Email", 254],
  ["website", "Website", 500],
  ["address", "Address", 500],
  ["city", "City", 140],
  ["state", "State", 140],
  ["postal_code", "Postal code", 32],
  ["country", "Country", 140],
] as const;
const notes = [
  ["description", "Description", 2000],
  ["products", "Products or services", 4000],
  ["promotion", "Promotional details", 4000],
] as const;

export default function Businesses() {
  const { businesses, setBusinesses, select, selected } = useVisit();
  const [index, edit] = useState(-1);
  const [error, setError] = useState("");
  const current = businesses[index];
  return (
    <main className="workspace">
      <WorkspaceHeader active="business" />
      <div className="wrap body narrow stack">
        <div>
          <h1>Business</h1>
          <p>
            Business details and logos stay in this tab until you refresh or
            close it. Only the business you select is sent when you generate.
          </p>
        </div>
        {businesses.map((b, i) => (
          <section className="row" key={i}>
            <h2>{b.name}</h2>
            <div className="tools">
              <button aria-pressed={i === selected} onClick={() => select(i)}>
                {i === selected ? "Selected" : "Select"}
              </button>
              <button
                onClick={() => {
                  edit(i);
                  setError("");
                }}
              >
                Edit
              </button>
              <button
                onClick={() => {
                  setBusinesses(businesses.filter((_, n) => n !== i));
                  select(-1);
                  edit(-1);
                  setError("");
                }}
              >
                Remove
              </button>
            </div>
          </section>
        ))}
        {businesses.length > 0 && <Link href="/">Back to Workspace →</Link>}
        <section>
          <h2>{current ? "Edit business" : "Add a business"}</h2>
          <form
            key={index}
            autoComplete="off"
            className="company-form stack"
            onSubmit={(e) => {
              e.preventDefault();
              const form = e.currentTarget;
              const data = new FormData(form);
              const business: Business = { name: "" };
              for (const [key] of [...fields, ...notes]) {
                const value = String(data.get(key) ?? "").trim();
                if (value) business[key] = value;
              }
              if (!business.name) {
                setError("Enter a business name.");
                return;
              }
              const logo = data.get("logo");
              if (logo instanceof File && logo.name) {
                if (!checkImage(logo)) {
                  setError("Choose a PNG, JPEG or WebP logo up to 5 MB.");
                  return;
                }
                business.logo = logo;
              } else if (current?.logo && !data.has("remove"))
                business.logo = current.logo;
              const next = [...businesses];
              const position = current ? index : next.length;
              next[position] = business;
              setBusinesses(next);
              select(position);
              form.reset();
              edit(-1);
              setError("");
            }}
          >
            <div className="profile-details">
              {fields.map(([key, label, max]) => (
                <label key={key}>
                  {label}
                  <input
                    name={key}
                    required={key === "name"}
                    type={
                      key === "email"
                        ? "email"
                        : key === "website"
                          ? "url"
                          : "text"
                    }
                    maxLength={max}
                    defaultValue={String(current?.[key] ?? "")}
                  />
                </label>
              ))}
            </div>
            {notes.map(([key, label, max]) => (
              <label key={key}>
                {label}
                <textarea
                  name={key}
                  maxLength={max}
                  defaultValue={String(current?.[key] ?? "")}
                />
              </label>
            ))}
            <label>
              Logo (optional, up to 5 MB)
              <input type="file" name="logo" accept={accept} />
            </label>
            {current?.logo && (
              <label>
                <input name="remove" type="checkbox" /> Remove{" "}
                {current.logo.name}
              </label>
            )}
            {error && <p role="alert">{error}</p>}
            <div className="tools">
              <button className="solid">
                {current ? "Apply changes" : "Add business"}
              </button>
              {current && (
                <button
                  type="button"
                  onClick={() => {
                    edit(-1);
                    setError("");
                  }}
                >
                  Cancel
                </button>
              )}
            </div>
          </form>
        </section>
      </div>
    </main>
  );
}
