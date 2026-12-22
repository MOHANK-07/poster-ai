export const formats = {
  instagram_portrait: ["Instagram portrait", 1080, 1350, "4:5"],
  instagram_square: ["Instagram square", 1080, 1080, "1:1"],
  instagram_story: ["Instagram story", 1080, 1920, "9:16"],
  whatsapp: ["WhatsApp sharing", 1080, 1080, "1:1"],
  a4: ["A4 portrait", 2480, 3508, "300 ppi"],
  custom: ["Custom", 1080, 1350, "Your size"],
} as const;
export type Format = keyof typeof formats;
