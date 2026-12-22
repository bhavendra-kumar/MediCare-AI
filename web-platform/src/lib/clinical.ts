export interface ParsedSectionBlock {
  type: "paragraph" | "bullets" | "numbered";
  text?: string;
  items?: string[];
}

export type ClinicalCategory =
  | "summary"
  | "abnormal"
  | "normal"
  | "risks"
  | "recommendations"
  | "metrics"
  | "general";

export interface ParsedAnalysisGroup {
  title: string;
  category: ClinicalCategory;
  blocks: ParsedSectionBlock[];
}

export interface ExtractedIndicator {
  label: string;
  detail: string;
  status: "abnormal" | "normal" | "info";
}

const MD_HEADING_RE = /^#{1,4}\s+(.+)/;
const NUMBERED_SECTION_HEADING_RE =
  /^\*{0,2}\d+\.\s*\*{0,2}\s*([A-Za-z][A-Za-z\s/&'-]{2,45})\*{0,2}:?\s*(.*)$/;
const BOLD_HEADING_RE = /^\*\*([A-Za-z][A-Za-z\s/&'-]{2,45})\*\*:?\s*(.*)$/;
const BULLET_LINE_RE = /^[*\-•]\s+(.+)/;
const NUMBERED_LINE_RE = /^\d+\.\s+(.+)/;
const BOLD_MARKER_GLOBAL_RE = /\*\*/g;
const TRAILING_COLON_RE = /:$/;
const ABNORMAL_CUE_RE =
  /\b(high|elevated|low|deficient|borderline|abnormal|outside|above|below|critical|positive)\b/;
const NORMAL_CUE_RE =
  /\b(normal|optimal|within normal|within reference|healthy|negative)\b/;
const PREVIEW_PREFIX_RE = /^[#*>\-\d.]+\s*/;

export function classifySectionHeading(heading: string): ClinicalCategory {
  const h = heading.toLowerCase();
  if (
    h.includes("summary") ||
    h.includes("overview") ||
    h.includes("impression") ||
    h.includes("సారాంశం") ||
    h.includes("सारांश") ||
    h.includes("சுருக்கம்") ||
    h.includes("സംഗ്രഹം") ||
    h.includes("ಸಾರಾಂಶ") ||
    h.includes("সারসংক্ষেপ") ||
    h.includes("गोषवारा")
  ) {
    return "summary";
  }
  if (
    h.includes("abnormal") ||
    h.includes("attention") ||
    h.includes("concern") ||
    h.includes("anomal") ||
    h.includes("elevated") ||
    h.includes("finding") ||
    h.includes("red") ||
    h.includes("yellow") ||
    h.includes("review") ||
    h.includes("శ్రద్ధ") ||
    h.includes("ఎరుపు") ||
    h.includes("సమీక్ష") ||
    h.includes("పసుపు") ||
    h.includes("ध्यान") ||
    h.includes("लाल") ||
    h.includes("समीक्षा") ||
    h.includes("पीला") ||
    h.includes("கவனம்") ||
    h.includes("மறுஆய்வு") ||
    h.includes("ശ്രദ്ധ") ||
    h.includes("അവലോകനം") ||
    h.includes("ಗಮನ") ||
    h.includes("ಪರಿಶೀಲನೆ") ||
    h.includes("মনোযোগ") ||
    h.includes("পর্যালোচনা") ||
    h.includes("लक्ष") ||
    h.includes("पुनरावलोकन")
  ) {
    return "abnormal";
  }
  if (
    h.includes("normal") ||
    h.includes("healthy") ||
    h.includes("within range") ||
    h.includes("green") ||
    h.includes("looking normal") ||
    h.includes("సాధారణ") ||
    h.includes("ఆకుపచ్చ") ||
    h.includes("सामान्य") ||
    h.includes("हरा") ||
    h.includes("சாதாரண") ||
    h.includes("பச்சை") ||
    h.includes("സാധാരണ") ||
    h.includes("പച്ച") ||
    h.includes("ಸಾಮಾನ್ಯ") ||
    h.includes("ಹಸಿರು") ||
    h.includes("স্বাভাবিক") ||
    h.includes("সবুজ") ||
    h.includes("हिरवा")
  ) {
    return "normal";
  }
  if (h.includes("risk") || h.includes("diagnos") || h.includes("warning") || h.includes("disclaimer") || h.includes("వైద్య గమనిక") || h.includes("अस्वीकरण")) {
    return "risks";
  }
  if (
    h.includes("recommend") ||
    h.includes("action") ||
    h.includes("next") ||
    h.includes("advice") ||
    h.includes("సూచనలు") ||
    h.includes("सुझाव") ||
    h.includes("பரிந்துரைகள்") ||
    h.includes("നിർദ്ദേശങ്ങൾ") ||
    h.includes("ಸಲಹೆಗಳು") ||
    h.includes("পরামর্শ") ||
    h.includes("सूचना")
  ) {
    return "recommendations";
  }
  if (h.includes("metric") || h.includes("vital") || h.includes("value") || h.includes("reading")) {
    return "metrics";
  }
  return "general";
}

export function parseReportAnalysis(text: string): ParsedAnalysisGroup[] {
  if (!text || !text.trim()) return [];

  const lines = text.split("\n");
  const groups: ParsedAnalysisGroup[] = [];
  let currentGroup: ParsedAnalysisGroup = {
    title: "Clinical Overview",
    category: "summary",
    blocks: [],
  };

  let bulletBuffer: string[] = [];
  let numberedBuffer: string[] = [];

  const flushLists = () => {
    if (bulletBuffer.length > 0) {
      currentGroup.blocks.push({ type: "bullets", items: bulletBuffer });
      bulletBuffer = [];
    }
    if (numberedBuffer.length > 0) {
      currentGroup.blocks.push({ type: "numbered", items: numberedBuffer });
      numberedBuffer = [];
    }
  };

  const pushGroupIfNonEmpty = () => {
    flushLists();
    if (currentGroup.blocks.length > 0) {
      groups.push(currentGroup);
    }
  };

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i].trim();
    if (!line) {
      flushLists();
      continue;
    }

    const firstChar = line.charCodeAt(0);

    // Markdown heading (# ... ####)
    if (firstChar === 35 /* '#' */) {
      const mdHeading = MD_HEADING_RE.exec(line);
      if (mdHeading) {
        pushGroupIfNonEmpty();
        const title = mdHeading[1]
          .replace(BOLD_MARKER_GLOBAL_RE, "")
          .replace(TRAILING_COLON_RE, "")
          .trim();
        currentGroup = {
          title,
          category: classifySectionHeading(title),
          blocks: [],
        };
        continue;
      }
    }

    // Bullet item (* / - / •) — check before heading regexes to avoid unnecessary backtracking
    if (firstChar === 45 /* '-' */ || firstChar === 8226 /* '•' */ || firstChar === 42 /* '*' */) {
      const bulletMatch = BULLET_LINE_RE.exec(line);
      if (bulletMatch) {
        if (numberedBuffer.length > 0) {
          currentGroup.blocks.push({ type: "numbered", items: numberedBuffer });
          numberedBuffer = [];
        }
        bulletBuffer.push(bulletMatch[1]);
        continue;
      }
    }

    // Numbered section heading or numbered list item
    if ((firstChar >= 48 && firstChar <= 57) || firstChar === 42 /* '*' */) {
      const numberedSectionHeading = NUMBERED_SECTION_HEADING_RE.exec(line);
      if (numberedSectionHeading) {
        const candidateTitle = numberedSectionHeading[1].trim();
        const trailing = numberedSectionHeading[2]?.trim();
        const knownCat = classifySectionHeading(candidateTitle);
        if (knownCat !== "general" || line.endsWith(":")) {
          pushGroupIfNonEmpty();
          currentGroup = {
            title: candidateTitle,
            category: knownCat,
            blocks: [],
          };
          if (trailing) {
            currentGroup.blocks.push({ type: "paragraph", text: trailing });
          }
          continue;
        }
      }

      if (firstChar === 42 /* '*' */) {
        const boldHeading = BOLD_HEADING_RE.exec(line);
        if (boldHeading) {
          const candidateTitle = boldHeading[1].trim();
          const trailing = boldHeading[2]?.trim();
          if (candidateTitle.length <= 40) {
            pushGroupIfNonEmpty();
            currentGroup = {
              title: candidateTitle,
              category: classifySectionHeading(candidateTitle),
              blocks: [],
            };
            if (trailing) {
              currentGroup.blocks.push({ type: "paragraph", text: trailing });
            }
            continue;
          }
        }
      } else {
        const numberedMatch = NUMBERED_LINE_RE.exec(line);
        if (numberedMatch) {
          if (bulletBuffer.length > 0) {
            currentGroup.blocks.push({ type: "bullets", items: bulletBuffer });
            bulletBuffer = [];
          }
          numberedBuffer.push(numberedMatch[1]);
          continue;
        }
      }
    }

    flushLists();
    currentGroup.blocks.push({ type: "paragraph", text: line });
  }

  pushGroupIfNonEmpty();
  return groups;
}

export function extractIndicatorsFromAnalysis(text: string): ExtractedIndicator[] {
  const groups = parseReportAnalysis(text);
  const indicators: ExtractedIndicator[] = [];

  const classifyLine = (item: string, sectionCategory: ClinicalCategory): ExtractedIndicator | null => {
    const clean = item.replace(BOLD_MARKER_GLOBAL_RE, "").trim();
    if (!clean || clean.length < 4) return null;
    const lower = clean.toLowerCase();

    if (
      lower.startsWith("none") ||
      lower.includes("no abnormal") ||
      lower.includes("no significant abnormalities")
    ) {
      return {
        label: "No flagged abnormalities",
        detail: clean,
        status: "normal",
      };
    }

    const colonIndex = clean.indexOf(":");
    const label =
      colonIndex > 2 && colonIndex < 55
        ? clean.slice(0, colonIndex).trim()
        : clean.slice(0, 48).trim() + (clean.length > 48 ? "…" : "");
    const detail = colonIndex > 2 && colonIndex < 55 ? clean.slice(colonIndex + 1).trim() : clean;

    const hasAbnormalCue = ABNORMAL_CUE_RE.test(lower);
    const hasNormalCue = NORMAL_CUE_RE.test(lower);

    if (sectionCategory === "abnormal" || (hasAbnormalCue && !hasNormalCue)) {
      return { label, detail, status: "abnormal" };
    }
    if (sectionCategory === "normal" || hasNormalCue) {
      return { label, detail, status: "normal" };
    }
    if (sectionCategory === "metrics") {
      return { label, detail, status: "info" };
    }
    return null;
  };

  for (const group of groups) {
    if (
      group.category !== "abnormal" &&
      group.category !== "normal" &&
      group.category !== "metrics"
    ) {
      continue;
    }
    for (const block of group.blocks) {
      if (block.items) {
        for (const item of block.items) {
          const parsed = classifyLine(item, group.category);
          if (parsed) {
            indicators.push(parsed);
            if (indicators.length >= 8) return indicators;
          }
        }
      } else if (block.text && block.text.length < 180) {
        const parsed = classifyLine(block.text, group.category);
        if (parsed) {
          indicators.push(parsed);
          if (indicators.length >= 8) return indicators;
        }
      }
    }
  }

  return indicators;
}

export function stripMarkdownPreview(text?: string): string {
  if (!text) return "No analysis summary available.";
  let start = 0;
  const len = text.length;
  while (start < len) {
    let end = text.indexOf("\n", start);
    if (end === -1) end = len;
    const cleaned = text
      .slice(start, end)
      .replace(PREVIEW_PREFIX_RE, "")
      .replace(BOLD_MARKER_GLOBAL_RE, "")
      .trim();
    if (cleaned.length > 18) return cleaned;
    start = end + 1;
  }
  return "Analysis ready to view.";
}

export function formatClinicalDate(dateInput?: string): string {
  if (!dateInput) return "Recently";
  const d = new Date(dateInput);
  if (isNaN(d.getTime())) return dateInput;
  return d.toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

export function getTimeGreeting(): string {
  const hour = new Date().getHours();
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

export interface UserProfileExtras {
  phone: string;
  dateOfBirth: string;
  bloodGroup: string;
  allergies: string;
  emergencyContact: string;
  address: string;
  emailVerified: boolean;
  verifiedAt: string;
}

const DEFAULT_PROFILE_EXTRAS: UserProfileExtras = {
  phone: "",
  dateOfBirth: "",
  bloodGroup: "",
  allergies: "",
  emergencyContact: "",
  address: "",
  emailVerified: false,
  verifiedAt: "",
};

export function getUserProfileExtras(email?: string): UserProfileExtras {
  if (typeof window === "undefined" || !email) return DEFAULT_PROFILE_EXTRAS;
  try {
    const raw = localStorage.getItem(`medicare_profile_${email}`);
    if (!raw) return DEFAULT_PROFILE_EXTRAS;
    return { ...DEFAULT_PROFILE_EXTRAS, ...JSON.parse(raw) };
  } catch {
    return DEFAULT_PROFILE_EXTRAS;
  }
}

export function saveUserProfileExtras(email: string, data: Partial<UserProfileExtras>) {
  if (typeof window === "undefined" || !email) return;
  const current = getUserProfileExtras(email);
  localStorage.setItem(`medicare_profile_${email}`, JSON.stringify({ ...current, ...data }));
}

export const SUPPORTED_LANGUAGES = [
  { code: "en", label: "English" },
  { code: "hi", label: "Hindi (हिन्दी)" },
  { code: "te", label: "Telugu (తెలుగు)" },
  { code: "ta", label: "Tamil (தமிழ்)" },
  { code: "ml", label: "Malayalam (മലയാളം)" },
  { code: "kn", label: "Kannada (ಕನ್ನಡ)" },
  { code: "bn", label: "Bengali (বাংলা)" },
  { code: "mr", label: "Marathi (मराठी)" },
] as const;

export function hasExplicitLanguagePreference(email?: string): boolean {
  if (typeof window === "undefined") return false;
  return Boolean(
    (email && localStorage.getItem(`medicare_lang_${email}`)) ||
      localStorage.getItem("medicare_lang")
  );
}

export function getStoredLanguage(email?: string): string {
  if (typeof window === "undefined") return "en";
  return (
    (email && localStorage.getItem(`medicare_lang_${email}`)) ||
    localStorage.getItem("medicare_lang") ||
    "en"
  );
}

export function setStoredLanguage(lang: string, email?: string) {
  if (typeof window === "undefined") return;
  localStorage.setItem("medicare_lang", lang);
  if (email) {
    localStorage.setItem(`medicare_lang_${email}`, lang);
  }
}

export function getReadNotificationIds(email?: string): string[] {
  if (typeof window === "undefined") return [];
  try {
    const key = `medicare_read_notifs_${email || "default"}`;
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : [];
  } catch {
    return [];
  }
}

export function saveReadNotificationIds(ids: string[], email?: string) {
  if (typeof window === "undefined") return;
  const key = `medicare_read_notifs_${email || "default"}`;
  localStorage.setItem(key, JSON.stringify(ids));
}
