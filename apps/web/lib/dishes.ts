/** "Kadai Paneer (Large)" and "Kadai Paneer" share one photo. */
export const dishPhoto = (name: string) =>
  `/dishes/${(name.split("(")[0] ?? name)
    .trim()
    .toLowerCase()
    .replace(/[^a-z]+/g, "-")}.webp`;

const ASK = "twiggy.ask";

/** Carries a craving from the front page, through signing in, to Genie. */
export const keepAsk = (text: string) => sessionStorage.setItem(ASK, text);
export function takeAsk(): string | null {
  const text = sessionStorage.getItem(ASK);
  sessionStorage.removeItem(ASK);
  return text;
}
