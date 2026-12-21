import { api, apiRequest, Profile, Row } from "../dashboard/api";
export const formats = {
  instagram_portrait: ["Instagram portrait", 1080, 1350, "4:5"],
  instagram_square: ["Instagram square", 1080, 1080, "1:1"],
  instagram_story: ["Instagram story", 1080, 1920, "9:16"],
  whatsapp: ["WhatsApp sharing", 1080, 1080, "1:1"],
  a4: ["A4 portrait", 2480, 3508, "300 ppi"],
  custom: ["Custom", 1080, 1350, "Your size"],
} as const;
export type Format = keyof typeof formats;
export const labels = {
  brand_name: "Brand name",
  headline: "Headline",
  subheadline: "Subheadline",
  offer: "Offer",
  supporting_description: "Supporting description",
  call_to_action: "Call to action",
  contact_details: "Contact details",
  footer: "Footer",
};
export type Summary = Row & {
  created_at: string;
  title: string | null;
  business_id: number;
  business_name: string;
  branch_name: string | null;
  branch_id: number | null;
  poster_format: Format;
  width: number;
  height: number;
  status: "draft";
};
export type Draft = Summary & {
  content: Record<keyof typeof labels, string>;
  user_instructions: string;
  voice_transcription: string;
  include_logo: boolean;
  reference_asset_id: number | null;
  selected_contacts: { label: string; value: string }[];
};
export const posters = <T>(
  path = "",
  method = "GET",
  data?: object,
  version?: string,
) => apiRequest<T>("/posters" + path, method, data, version);
export async function profiles() {
  const rows: Profile[] = [];
  for (;;) {
    const batch = await api<Profile[]>("?offset=" + rows.length + "&limit=100");
    rows.push(...batch);
    if (batch.length < 100) return rows;
  }
}

export type Generation = {
  stage: string | null;
  status: "idle" | "generating" | "ready" | "failed";
  revision: number;
  error: string | null;
  error_code: string | null;
  retryable: boolean;
  retry_at: string | null;
};
export function generatePoster(draft: Draft, revision: number) {
  return posters<Generation>(
    "/" + draft.id + "/generate-image",
    "POST",
    { revision },
    draft.updated_at,
  );
}
