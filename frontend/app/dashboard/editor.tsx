import { useEffect, useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { X, ShieldCheck } from "lucide-react";
import { api, Branch, Contact, Profile, kinds, Asset, explain } from "./api";

export type Edit =
  | { type: "business"; item?: Profile }
  | { type: "branch"; item?: Branch }
  | { type: "contact"; item?: Contact }
  | { type: "asset"; kind: Asset["kind"] };
const short = z.string().trim().max(140).optional();
const place = z.object({
  name: z.string().trim().min(1, "Enter a name.").max(140),
  description: z.string().trim().max(2000).optional(),
  city: short,
  state: short,
  country: short,
  address: z.string().trim().max(500).optional(),
  postal_code: z.string().trim().max(32).optional(),
  email: z
    .string()
    .trim()
    .email("Enter a valid email.")
    .or(z.literal(""))
    .optional(),
});
const schemas = {
  business: place.extend({
    category: short,
    website: z
      .string()
      .trim()
      .url("Enter a full website address.")
      .regex(/^https?:\/\//i, "Start with https:// or http://")
      .or(z.literal(""))
      .optional(),
  }),
  branch: place.extend({ is_primary: z.boolean().optional() }),
  contact: z
    .object({
      type: z.enum(["email", "phone"]),
      label: short,
      description: z.string().trim().max(2000).optional(),
      value: z.string().trim().max(254),
      branch_id: z.string(),
      is_primary: z.boolean(),
    })
    .superRefine(({ type, value }, ctx) => {
      if (
        type === "phone"
          ? !/^\+?[0-9]{7,15}$/.test(value.replace(/[ ().-]/g, ""))
          : !z.string().email().safeParse(value).success
      )
        ctx.addIssue({
          code: "custom",
          path: ["value"],
          message:
            type === "phone"
              ? "Enter a valid phone number with 7–15 digits."
              : "Enter a valid email address.",
        });
    }),
  asset: z.object({ kind: z.enum(["logo", "secondary_logo", "reference"]) }),
};
type Values = Record<string, string | boolean>;
function defaults(edit: Edit): Values {
  if (edit.type === "asset") return { kind: edit.kind };
  const values: Values = {};
  for (const [key, value] of Object.entries(edit.item || {}))
    if (typeof value !== "number") values[key] = value ?? "";
  if (edit.type === "contact") {
    values.branch_id = String(edit.item?.branch_id ?? "");
    values.type = edit.item?.type || "phone";
  }
  return values;
}

export default function Editor({
  edit,
  id,
  branches,
  close,
  saved,
}: {
  edit: Edit;
  id: number;
  branches: Branch[];
  close: () => void;
  saved: (message: string, created?: number) => void;
}) {
  const { type } = edit;
  const item = "item" in edit ? edit.item : undefined;
  const [file, setFile] = useState<File>();
  const [preview, setPreview] = useState("");
  const [error, setError] = useState("");
  const lock = useRef(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const {
    register,
    watch,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<Values>({
    defaultValues: defaults(edit),
    resolver: zodResolver(schemas[type] as z.ZodType<Values, Values>),
  });
  useEffect(() => {
    const el = dialog.current!;
    el.showModal();
    return () => el.close();
  }, []);
  useEffect(() => {
    if (!file) {
      setPreview("");
      return;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  const field = (name: string, label: string, wide = false) => (
    <label className={wide ? "wide" : ""}>
      {label}
      {name === "description" ? (
        <textarea rows={2} {...register(name)} />
      ) : (
        <input
          list={name === "category" ? "categories" : undefined}
          {...register(name)}
          type={name === "email" ? "email" : "text"}
        />
      )}
      {errors[name] && <small role="alert">{errors[name]?.message}</small>}
    </label>
  );
  const primary = (
    <label className="wide tick">
      <input
        type="checkbox"
        {...register("is_primary")}
        disabled={edit.type === "branch" && edit.item?.is_primary}
      />
      Primary {type}
    </label>
  );
  async function submit(values: Values) {
    if (lock.current) return;
    if (type === "asset" && !file) {
      setError("Choose an image to upload.");
      return;
    }
    lock.current = true;
    setError("");
    let businessId = id;
    try {
      if (type !== "asset") {
        const body: Record<string, unknown> = Object.fromEntries(
          Object.entries(values).map(([k, v]) => [k, v === "" ? null : v]),
        );
        if (body.branch_id) body.branch_id = Number(body.branch_id);
        if (edit.type === "branch" && edit.item?.is_primary)
          body.is_primary = true;
        const path =
          type === "business"
            ? ""
            : "/" + id + (type === "branch" ? "/branches" : "/contacts");
        const result = await api<Profile>(
          path + (item ? "/" + item.id : ""),
          item ? "PATCH" : "POST",
          body,
          item?.updated_at,
        );
        if (type === "business") businessId = result.id;
      }
      if (file) {
        const form = new FormData();
        form.append("file", file);
        form.append("kind", String(values.kind || "logo"));
        try {
          await api("/" + businessId + "/assets", "POST", form);
        } catch (e) {
          if (type === "business") {
            saved(
              "Profile saved. Logo upload failed. " + explain(e),
              businessId,
            );
            return;
          }
          throw e;
        }
      }
      saved(
        type === "asset" ? "Image uploaded." : "Changes saved.",
        type === "business" && !item ? businessId : undefined,
      );
    } catch (e) {
      setError(explain(e));
      lock.current = false;
    }
  }
  const title =
    type === "asset" ? "Upload brand asset" : (item ? "Edit " : "Add ") + type;
  return (
    <dialog
      ref={dialog}
      aria-labelledby="editor-title"
      onCancel={(e) => {
        e.preventDefault();
        if (!isSubmitting) close();
      }}
    >
      <div className="row">
        <h2 id="editor-title">{title}</h2>
        <button aria-label="Close" disabled={isSubmitting} onClick={close}>
          <X size={18} />
        </button>
      </div>
      <form method="post" noValidate onSubmit={handleSubmit(submit)}>
        {(type === "business" || type === "branch") && (
          <>
            <fieldset>
              <legend>Basic information</legend>
              {field(
                "name",
                type === "business" ? "Business name *" : "Branch name *",
                type === "branch",
              )}
              {type === "business" && (
                <>
                  {field("category", "Category")}
                  <datalist id="categories">
                    {[
                      "Food & Beverage",
                      "Restaurant & Cafe",
                      "Retail & Shopping",
                      "Fashion & Clothing",
                      "Beauty & Wellness",
                      "Healthcare",
                      "Education",
                      "Technology",
                      "Real Estate",
                      "Travel & Tourism",
                      "Automotive",
                      "Finance & Insurance",
                      "Professional Services",
                      "Entertainment",
                      "Events & Hospitality",
                      "Manufacturing",
                      "Other",
                    ].map((x) => (
                      <option key={x} value={x} />
                    ))}
                  </datalist>
                </>
              )}
              {field("description", "Description", true)}
            </fieldset>
            <fieldset>
              <legend>
                {type === "business" ? "Primary address" : "Branch address"}
              </legend>
              {field("address", "Street address", true)}
              {field("city", "City")}
              {field("state", "State")}
              {field("postal_code", "Postal code")}
              {field("country", "Country")}
            </fieldset>
            <fieldset>
              <legend>Contact information</legend>
              {field("email", "Email")}
              {type === "business" ? field("website", "Website") : primary}
            </fieldset>
          </>
        )}
        {type === "contact" && (
          <fieldset>
            <legend>Contact details</legend>
            <label>
              Type
              <select {...register("type")}>
                <option value="phone">Phone</option>
                <option value="email">Email</option>
              </select>
            </label>
            {field(
              "value",
              watch("type") === "phone" ? "Phone number *" : "Email address *",
            )}
            {field("label", "Label")}
            <label>
              Applies to
              <select {...register("branch_id")}>
                <option value="">Entire business</option>
                {branches.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}
                  </option>
                ))}
              </select>
            </label>
            {field("description", "Description", true)}
            {primary}
          </fieldset>
        )}
        {(type === "asset" || type === "business") && (
          <fieldset>
            <legend>
              {type === "business" ? "Business logo" : "Brand image"}
            </legend>
            {type === "asset" && (
              <label className="wide">
                Image type
                <select {...register("kind")}>
                  {Object.entries(kinds).map(([k, label]) => (
                    <option value={k} key={k}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <label className="wide">
              {type === "business" ? "Choose or replace logo" : "Choose image"}
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (
                    f &&
                    (f.size > 5242880 ||
                      !["image/png", "image/jpeg", "image/webp"].includes(
                        f.type,
                      ))
                  ) {
                    setError("Choose a PNG, JPEG or WebP image up to 5 MB.");
                    e.target.value = "";
                    setFile(undefined);
                    return;
                  }
                  setError("");
                  setFile(f);
                }}
              />
            </label>
            <small className="wide">
              PNG, JPEG or WebP. Choosing a logo replaces the current logo of
              that type.
            </small>
            {preview && (
              <img className="thumb" src={preview} alt="Image preview" />
            )}
          </fieldset>
        )}
        {type === "business" && (
          <p className="privacy">
            <ShieldCheck size={22} />
            Your profiles and assets are private to your account. When you
            generate a poster, selected business details and reference images
            are sent to Cloudflare. Logos are placed locally.
          </p>
        )}
        {error && <p role="alert">{error}</p>}
        <div className="actions">
          <button disabled={isSubmitting} type="button" onClick={close}>
            Cancel
          </button>
          <button disabled={isSubmitting} className="solid">
            {isSubmitting
              ? "Saving…"
              : type === "asset"
                ? "Upload image"
                : "Save " + type}
          </button>
        </div>
      </form>
    </dialog>
  );
}
