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

const categories = {
  "Food & hospitality": ["Restaurant", "Cafe", "Bakery", "Food Truck", "Hotel"],
  "Shopping & retail": [
    "Grocery Store",
    "Supermarket",
    "Clothing & Fashion",
    "Jewellery",
    "Electronics",
    "Retail Store",
  ],
  "Health & personal care": [
    "Beauty Salon",
    "Spa & Wellness",
    "Healthcare & Medical",
    "Fitness & Gym",
  ],
  "Education & business": [
    "Education & Training",
    "Technology & IT Services",
    "Professional Services",
  ],
  "Property & home": [
    "Real Estate",
    "Home Services",
    "Construction",
    "Furniture & Home Decor",
  ],
  "Travel & events": [
    "Automobile & Repair",
    "Travel & Tourism",
    "Event Management",
    "Photography",
  ],
};

const fields = [
  ["name", "Business name", 140, "e.g., Foody Restaurant"],
  ["category", "Category", 140, "Select a category"],
  ["branch", "Branch", 140, "e.g., Main Branch"],
  ["phone", "Phone numbers", 254, "e.g., +91 99999 88888"],
  ["email", "Email", 254, "e.g., contact@example.com"],
  ["website", "Website", 500, "e.g., https://www.example.com"],
  ["address", "Address", 500, "e.g., 37 Main Road, Near Bus Stand"],
  ["city", "City", 140, "e.g., Dindigul"],
  ["state", "State", 140, "e.g., Tamil Nadu"],
  ["postal_code", "Postal code", 32, "e.g., 624001"],
  ["country", "Country", 140, "e.g., India"],
  [
    "description",
    "Description",
    2000,
    "e.g., A family restaurant serving authentic South Indian food.",
  ],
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
              for (const [key] of fields) {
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
              {fields.map(([key, label, max, placeholder]) => {
                const props = {
                  name: key,
                  defaultValue: String(current?.[key] ?? ""),
                };
                if (key === "category")
                  return (
                    <label key={key}>
                      {label}
                      <select {...props}>
                        <option value="">{placeholder}</option>
                        {Object.entries(categories).map(([group, options]) => (
                          <optgroup key={group} label={group}>
                            {options.map((option) => (
                              <option key={option} value={option}>
                                {option}
                              </option>
                            ))}
                          </optgroup>
                        ))}
                        <option value="Other">Other</option>
                      </select>
                    </label>
                  );
                if (key === "address" || key === "description")
                  return (
                    <label key={key} className="col-span-full">
                      {label}
                      <textarea
                        {...props}
                        rows={key === "address" ? 4 : 2}
                        maxLength={max}
                        placeholder={placeholder}
                      />
                    </label>
                  );
                return (
                  <label key={key}>
                    {label}
                    <input
                      {...props}
                      required={key === "name"}
                      type={
                        key === "email"
                          ? "email"
                          : key === "website"
                            ? "url"
                            : "text"
                      }
                      maxLength={max}
                      placeholder={placeholder}
                    />
                  </label>
                );
              })}
            </div>
            <label>
              Logo (optional, up to 5 MB)
              <input
                type="file"
                name="logo"
                accept={accept}
                aria-describedby="logo-example"
              />
              <small id="logo-example">
                PNG, JPEG or WebP, e.g., a transparent logo.png
              </small>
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
