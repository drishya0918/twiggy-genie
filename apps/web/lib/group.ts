import { api } from "./api";
import { ALLERGENS, type Diet } from "./profile";

export type Member = { id: string; name: string; diet: Diet; allergens: string[] };
export type Group = { code: string; expires_at: string; members: Member[]; avoiding: string[] };
export type Plan = {
  restaurant: string;
  picks: { member: string; dish_id: string; dish: string }[];
};
export type Invite = { host: string; names: string[] };

export const startGroup = () => api<Group>("/api/groups", { method: "POST" });
export const myGroup = () => api<Group | null>("/api/groups/mine");
export const endGroup = () => api<void>("/api/groups/mine", { method: "DELETE" });
export const removeMember = (id: string) =>
  api<void>(`/api/groups/mine/members/${id}`, { method: "DELETE" });
export const planGroup = () => api<Plan>("/api/groups/mine/plan", { method: "POST" });
export const getInvite = (code: string) =>
  api<Invite>(`/api/groups/join/${encodeURIComponent(code)}`);
export type MyShare = {
  restaurant: string | null;
  dish: string | null;
  total_paise: number | null;
};
export const getMyShare = (code: string, member: string) =>
  api<MyShare>(`/api/groups/join/${encodeURIComponent(code)}/share/${member}`);
export const joinGroup = (code: string, me: { name: string; diet: Diet; allergens: string[] }) =>
  api<{ member_id: string }>(`/api/groups/join/${encodeURIComponent(code)}`, {
    method: "POST",
    body: JSON.stringify(me),
  });

/** "peanut", "peanut and egg", "peanut, egg and soy" */
export function list(words: string[]): string {
  if (words.length < 2) return words.join("");
  return `${words.slice(0, -1).join(", ")} and ${words[words.length - 1]}`;
}

export const allergenList = (codes: string[]) =>
  list(codes.map((code) => (ALLERGENS[code] ?? code).toLowerCase()));
