import { useEffect, useState } from "react";
import { api, Contact, Detail, Profile, explain, imageUrl } from "./api";
import { address } from "./profile";

const categories = [
  "Food & Beverage",
  "Retail",
  "Education",
  "Healthcare",
  "Beauty & Wellness",
  "Technology",
  "Real Estate",
  "Travel",
  "Professional Services",
  "Other",
];
export default function Editor({
  detail,
  saved,
  cancel,
}: {
  detail?: Detail;
  saved: (message: string, id: number) => void;
  cancel?: () => void;
}) {
  const [company, setCompany] = useState(detail?.business);
  const [phone, setPhone] = useState(
    () =>
      detail?.contacts
        .filter((c) => !c.branch_id && c.type === "phone")
        .sort((a, b) => Number(b.is_primary) - Number(a.is_primary))[0],
  );
  const email =
    company?.email ||
    detail?.contacts
      .filter((c) => !c.branch_id && c.type === "email")
      .sort((a, b) => Number(b.is_primary) - Number(a.is_primary))[0]?.value;
  const [file, setFile] = useState<File>();
  const [preview, setPreview] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!file) {
      setPreview("");
      return;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  const logo =
    preview || (company?.logo_id ? imageUrl(company.id, company.logo_id) : "");
  const original = company ? address(company) : "";
  return (
    <form
      className="company-form stack"
      onSubmit={async (e) => {
        e.preventDefault();
        if (busy) return;
        const fields = new FormData(e.currentTarget);
        const value = (k: string) => String(fields.get(k) || "").trim();
        const number = value("phone").replace(/[ ().-]/g, "");
        if (!value("name")) return setError("Enter a company name.");
        if (number && !/^\+?[0-9]{7,15}$/.test(number))
          return setError("Enter a phone number with 7–15 digits.");
        setBusy(true);
        setError("");
        let updated = false;
        try {
          const data = {
            name: value("name"),
            category: value("category") || null,
            description: value("description") || null,
            email: value("email") || null,
            ...(original !== value("address")
              ? {
                  address: value("address") || null,
                  city: null,
                  state: null,
                  country: null,
                  postal_code: null,
                }
              : {}),
          };
          const b = await api<Profile>(
            company ? "/" + company.id : "",
            company ? "PATCH" : "POST",
            data,
            company?.updated_at,
          );
          updated = true;
          setCompany(b);
          if (number && number !== phone?.value) {
            const path = "/" + b.id + "/contacts";
            setPhone(
              await api<Contact>(
                phone ? path + "/" + phone.id : path,
                phone ? "PATCH" : "POST",
                phone
                  ? { value: number }
                  : { type: "phone", value: number, is_primary: true },
                phone?.updated_at,
              ),
            );
          }
          if (file) {
            const body = new FormData();
            body.append("file", file);
            body.append("kind", "logo");
            await api("/" + b.id + "/assets", "POST", body);
          }
          saved("Company information saved.", b.id);
        } catch (err) {
          setError(
            (updated
              ? "Company saved. Check the phone and logo before retrying. "
              : "") + explain(err),
          );
        } finally {
          setBusy(false);
        }
      }}
    >
      <h1>{detail ? "Company information" : "Add business"}</h1>
      <fieldset disabled={busy}>
        <label>
          Company name
          <input
            name="name"
            required
            maxLength={140}
            defaultValue={company?.name}
          />
        </label>
        <label>
          Business category
          <select name="category" defaultValue={company?.category || ""}>
            <option value="">Select a category</option>
            {Array.from(new Set([company?.category, ...categories])).map(
              (c) => c && <option key={c}>{c}</option>,
            )}
          </select>
        </label>
        <label>
          Company description
          <textarea
            name="description"
            rows={3}
            maxLength={2000}
            defaultValue={company?.description}
          />
        </label>
        <label>
          Business address
          <textarea
            name="address"
            rows={3}
            maxLength={Math.max(500, original.length)}
            defaultValue={original}
          />
        </label>
        <label>
          Contact email
          <input
            type="email"
            name="email"
            defaultValue={email}
            maxLength={254}
          />
        </label>
        <label>
          Contact phone number
          <input
            type="tel"
            name="phone"
            required={!!phone}
            defaultValue={phone?.value}
            maxLength={32}
          />
        </label>
      </fieldset>
      <div className="tools">
        <h2>Company logo</h2>
        {logo && <img className="logo" alt="Company logo" src={logo} />}
        <label className="file-action">
          {logo ? "Replace logo" : "Upload logo"}
          <input
            type="file"
            disabled={busy}
            accept="image/png,image/jpeg,image/webp"
            onChange={(e) => {
              const f = e.target.files?.[0];
              e.target.value = "";
              if (!f) return;
              if (
                !["image/png", "image/jpeg", "image/webp"].includes(f.type) ||
                f.size > 5242880
              )
                return setError("Choose a PNG, JPEG or WebP up to 5 MB.");
              setError("");
              setFile(f);
            }}
          />
        </label>
      </div>
      {error && <p role="alert">{error}</p>}
      <div className="tools">
        <button disabled={busy} className="solid">
          {busy ? "Saving…" : "Save Changes"}
        </button>
        {cancel && (
          <button type="button" onClick={cancel}>
            Cancel
          </button>
        )}
      </div>
    </form>
  );
}
