import { api } from "./api";

export const CITIES = ["Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"] as const;

export const DIETS = [
  { id: "nonveg", label: "Everything", detail: "No diet limits" },
  { id: "egg", label: "Eggetarian", detail: "Vegetarian plus egg" },
  { id: "veg", label: "Vegetarian", detail: "No meat, fish or egg" },
  { id: "jain", label: "Jain", detail: "No onion, garlic or root vegetables" },
] as const;

export const ALLERGENS: Record<string, string> = {
  peanut: "Peanut",
  tree_nut: "Tree nuts",
  dairy: "Dairy",
  egg: "Egg",
  gluten: "Gluten",
  soy: "Soy",
  shellfish: "Shellfish",
  fish: "Fish",
  sesame: "Sesame",
  mustard: "Mustard",
};

export type Diet = (typeof DIETS)[number]["id"];
export type Address = {
  id: string;
  label: string;
  line: string;
  city: string;
  is_default: boolean;
};
export type Profile = {
  diet: Diet;
  allergens: string[];
  budget_inr: number | null;
  city: string | null;
  addresses: Address[];
  default_address: Address | null;
};

export const getProfile = () => api<Profile>("/api/profile");

export type ProfileForm = {
  diet: Diet;
  allergens: string[];
  budget: string;
  city: string;
  line: string;
};

export const toForm = (p?: Profile): ProfileForm => ({
  diet: p?.diet ?? "nonveg",
  allergens: p?.allergens ?? [],
  budget: p?.budget_inr ? String(p.budget_inr) : "",
  city: p?.default_address?.city ?? p?.city ?? "Bengaluru",
  line: p?.default_address?.line ?? "",
});

/** Saves the food limits, and a new default address only when it actually changed. */
export async function saveProfile(form: ProfileForm, before?: Profile) {
  const budget = Number.parseInt(form.budget, 10);
  await api("/api/profile", {
    method: "PATCH",
    body: JSON.stringify({
      diet: form.diet,
      allergens: form.allergens,
      budget_inr: Number.isFinite(budget) ? budget : null,
      city: form.city,
    }),
  });
  const line = form.line.trim();
  const same = before?.default_address?.line === line && before.default_address.city === form.city;
  if (line && !same) {
    await api("/api/profile/addresses", {
      method: "POST",
      body: JSON.stringify({ label: "Home", line, city: form.city, make_default: true }),
    });
  }
  return getProfile();
}
