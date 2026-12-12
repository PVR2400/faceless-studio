// Sarvam Bulbul voice catalog (v3: 37 voices; v4-flash: featured personas).
// Speaker IDs are case-sensitive and model-specific — v3 names do NOT work
// with bulbul:v4-flash and vice versa.

export type VoiceOption = {
  id: string;
  label: string;
  gender: "Male" | "Female";
  tag?: string;
  recommended?: boolean;
};

export const TTS_MODELS = [
  { value: "bulbul:v3", label: "Bulbul v3 (37 voices)" },
  { value: "bulbul:v4-flash", label: "Bulbul v4 Flash (200+ personas)" },
] as const;

export const PACE_PRESETS = [
  { value: 0.75, label: "Slow (0.75×)" },
  { value: 0.92, label: "Deadpan Documentary (0.92×)" },
  { value: 1.0, label: "Normal (1.0×)" },
  { value: 1.02, label: "1.02×" },
  { value: 1.05, label: "1.05×" },
  { value: 1.08, label: "Newscaster (1.08×)" },
  { value: 1.1, label: "1.10×" },
  { value: 1.15, label: "Brisk (1.15×)" },
  { value: 1.25, label: "1.25×" },
  { value: 1.5, label: "Fast (1.5×)" },
] as const;

const v3Male: VoiceOption[] = [
  { id: "shubh", label: "Shubh", gender: "Male", tag: "default · confident", recommended: true },
  { id: "ratan", label: "Ratan", gender: "Male", tag: "clear · great for Telugu", recommended: true },
  { id: "mani", label: "Mani", gender: "Male", tag: "top-rated quality" },
  { id: "kabir", label: "Kabir", gender: "Male", tag: "rich & cinematic" },
  { id: "aditya", label: "Aditya", gender: "Male", tag: "modern & crisp" },
  { id: "rahul", label: "Rahul", gender: "Male" },
  { id: "rohan", label: "Rohan", gender: "Male" },
  { id: "amit", label: "Amit", gender: "Male" },
  { id: "dev", label: "Dev", gender: "Male" },
  { id: "varun", label: "Varun", gender: "Male", tag: "deep · dramatic/suspense" },
  { id: "manan", label: "Manan", gender: "Male" },
  { id: "sumit", label: "Sumit", gender: "Male" },
  { id: "aayan", label: "Aayan", gender: "Male" },
  { id: "ashutosh", label: "Ashutosh", gender: "Male" },
  { id: "advait", label: "Advait", gender: "Male" },
  { id: "anand", label: "Anand", gender: "Male" },
  { id: "tarun", label: "Tarun", gender: "Male" },
  { id: "sunny", label: "Sunny", gender: "Male" },
  { id: "gokul", label: "Gokul", gender: "Male" },
  { id: "vijay", label: "Vijay", gender: "Male" },
  { id: "mohit", label: "Mohit", gender: "Male" },
  { id: "rehan", label: "Rehan", gender: "Male" },
  { id: "soham", label: "Soham", gender: "Male" },
];

const v3Female: VoiceOption[] = [
  { id: "priya", label: "Priya", gender: "Female", tag: "cheerful · best for Telugu", recommended: true },
  { id: "ishita", label: "Ishita", gender: "Female", tag: "top-rated · great for Telugu", recommended: true },
  { id: "neha", label: "Neha", gender: "Female" },
  { id: "pooja", label: "Pooja", gender: "Female" },
  { id: "ritu", label: "Ritu", gender: "Female" },
  { id: "simran", label: "Simran", gender: "Female" },
  { id: "kavya", label: "Kavya", gender: "Female" },
  { id: "shreya", label: "Shreya", gender: "Female" },
  { id: "roopa", label: "Roopa", gender: "Female" },
  { id: "tanya", label: "Tanya", gender: "Female" },
  { id: "shruti", label: "Shruti", gender: "Female" },
  { id: "suhani", label: "Suhani", gender: "Female" },
  { id: "kavitha", label: "Kavitha", gender: "Female" },
  { id: "rupali", label: "Rupali", gender: "Female", tag: "elegant & refined" },
];

const v4Male: VoiceOption[] = [
  { id: "tarun_te_narration", label: "Tarun (Telugu Narration)", gender: "Male", tag: "Telugu narration", recommended: true },
  { id: "anand_hi_documentary", label: "Anand (Documentary)", gender: "Male", tag: "documentary · deadpan-friendly", recommended: true },
  { id: "mahesh_hi_documentary", label: "Mahesh (Documentary)", gender: "Male", tag: "documentary" },
  { id: "ratan_hi_documentary", label: "Ratan (Documentary)", gender: "Male", tag: "documentary" },
  { id: "girish_en_documentary", label: "Girish (Documentary EN)", gender: "Male", tag: "documentary · English" },
  { id: "anand_hi_news", label: "Anand (News)", gender: "Male", tag: "newscaster" },
  { id: "ashok_hi_news", label: "Ashok (News)", gender: "Male", tag: "newscaster" },
  { id: "shubh_en_narration", label: "Shubh (Narration EN)", gender: "Male", tag: "narration · English" },
  { id: "shubh_enhi_ads", label: "Shubh (Default Persona)", gender: "Male", tag: "v4 default" },
];

const v4Female: VoiceOption[] = [
  { id: "kavitha_te_narration", label: "Kavitha (Telugu Narration)", gender: "Female", tag: "Telugu narration", recommended: true },
  { id: "shreya_hi_news", label: "Shreya (News)", gender: "Female", tag: "newscaster" },
  { id: "simran_hi_news", label: "Simran (News)", gender: "Female", tag: "newscaster" },
  { id: "simran_hi_news_breaking", label: "Simran (Breaking News)", gender: "Female", tag: "breaking news" },
  { id: "roopa_hi_narration", label: "Roopa (Narration)", gender: "Female", tag: "narration" },
  { id: "tanya_hi_narration", label: "Tanya (Narration)", gender: "Female", tag: "narration" },
  { id: "simran_en_narration", label: "Simran (Narration EN)", gender: "Female", tag: "narration · English" },
];

export function voicesForModel(model: string): VoiceOption[] {
  return model === "bulbul:v4-flash"
    ? [...v4Male, ...v4Female]
    : [...v3Male, ...v3Female];
}

export function voiceLabel(model: string, voiceId: string | null | undefined): string {
  if (!voiceId) return model === "bulbul:v4-flash" ? "Default persona" : "Default (Shubh)";
  const found =
    voicesForModel(model).find((v) => v.id === voiceId) ??
    [...v3Male, ...v3Female, ...v4Male, ...v4Female].find((v) => v.id === voiceId);
  return found ? found.label : voiceId;
}
