/** Choosing a voice for spoken replies. The list comes from the browser and the device. */

export type VoiceInfo = Pick<SpeechSynthesisVoice, "name" | "lang" | "voiceURI" | "localService">;

const base = (lang: string) => lang.toLowerCase().split(/[-_]/)[0];
const isHindi = (text: string) => /[\u0900-\u097f]/.test(text);

/** Hindi script needs a Hindi voice, whatever the menu says. */
export const spokenLanguage = (text: string, chosen: string) => (isHindi(text) ? "hi-IN" : chosen);

/** Newer voices sound like people. The names are the only way to tell them apart. */
function score(voice: VoiceInfo, lang: string): number {
  const sameRegion = voice.lang.toLowerCase().replace("_", "-") === lang.toLowerCase();
  return (
    (/natural|neural|premium|enhanced/i.test(voice.name) ? 8 : 0) +
    (sameRegion ? 5 : 0) +
    (/google|siri/i.test(voice.name) ? 3 : 0) -
    (/desktop|compact|espeak/i.test(voice.name) ? 2 : 0)
  );
}

/** Voices that can read this language, most natural first. */
export function voicesFor<V extends VoiceInfo>(voices: readonly V[], lang: string): V[] {
  return voices
    .filter((v) => base(v.lang) === base(lang))
    .sort((a, b) => score(b, lang) - score(a, lang) || a.name.localeCompare(b.name));
}

/** The person's own choice if this device still has it, or else the best one. */
export function pickVoice<V extends VoiceInfo>(
  voices: readonly V[],
  lang: string,
  chosen: string | undefined,
): V | undefined {
  const fitting = voicesFor(voices, lang);
  return fitting.find((v) => v.voiceURI === chosen) ?? fitting[0];
}

/** "Microsoft Zira - English (United States)" is a lot to read in a small menu. */
export function voiceLabel(voice: VoiceInfo): string {
  const [, region] = voice.lang.split(/[-_]/);
  const name = voice.name
    .replace(/^(Microsoft|Google)\s+/i, "")
    .replace(/\s+Online\b/i, "")
    .replace(/\s*\((Natural)\)/i, " natural")
    .replace(/\s+-\s+.*$/, "")
    .trim();
  return region ? `${name}, ${region.toUpperCase()}` : name;
}

export const SAMPLE: Record<string, string> = {
  "en-IN": "Hi, I'm Genie. What are you craving?",
  "hi-IN": "नमस्ते, मैं जिनी हूँ। आज क्या खाना है?",
};
