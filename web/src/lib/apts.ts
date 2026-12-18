// AP / TS SSC (SCERT state syllabus) chapter lists for the lesson chapter
// picker — used for English-medium "AP / TS SSC" and for Telugu lessons.
// Typed from the SCERT textbooks' contents pages; review against the current
// books (AP has been moving to NCERT-based books — CBSE lists may fit there).
// A chapter written "English · తెలుగు" shows both names.

import { cbseChapters, type ChapterGroup } from "./cbse";

const A: Record<string, Record<string, ChapterGroup[]>> = {
  "Class 10": {
    Mathematics: [
      {
        chapters: [
          "Real Numbers · వాస్తవ సంఖ్యలు",
          "Sets · సమితులు",
          "Polynomials · బహుపదులు",
          "Pair of Linear Equations in Two Variables · రెండు చరరాశులలో రేఖీయ సమీకరణాల జత",
          "Quadratic Equations · వర్గ సమీకరణాలు",
          "Progressions · శ్రేఢులు",
          "Coordinate Geometry · నిరూపక జ్యామితి",
          "Similar Triangles · సరూప త్రిభుజాలు",
          "Tangents and Secants to a Circle · వృత్తానికి స్పర్శరేఖలు మరియు ఛేదనరేఖలు",
          "Mensuration · క్షేత్రమితి",
          "Trigonometry · త్రికోణమితి",
          "Applications of Trigonometry · త్రికోణమితి అనువర్తనాలు",
          "Probability · సంభావ్యత",
          "Statistics · సాంఖ్యక శాస్త్రం",
        ],
      },
    ],
    "Physical Science": [
      {
        chapters: [
          "Reflection of Light at Curved Surfaces",
          "Chemical Equations",
          "Acids, Bases and Salts",
          "Refraction of Light at Curved Surfaces",
          "Human Eye and Colourful World",
          "Structure of Atom",
          "Classification of Elements – The Periodic Table",
          "Chemical Bonding",
          "Electric Current",
          "Electromagnetism",
          "Principles of Metallurgy",
          "Carbon and its Compounds",
        ],
      },
    ],
    Biology: [
      {
        chapters: [
          "Nutrition · పోషణ",
          "Respiration · శ్వాసక్రియ",
          "Transportation · ప్రసరణ",
          "Excretion · విసర్జన",
          "Coordination · నియంత్రణ మరియు సమన్వయం",
          "Reproduction · ప్రత్యుత్పత్తి",
          "Coordination in Life Processes · జీవక్రియలలో సమన్వయం",
          "Heredity · అనువంశికత",
          "Our Environment · మన పర్యావరణం",
          "Natural Resources · సహజ వనరులు",
        ],
      },
    ],
    "Social Studies": [
      {
        book: "Part I — Resources, Development and Equity",
        chapters: [
          "India: Relief Features",
          "Ideas of Development",
          "Production and Employment",
          "Climate of India",
          "Indian Rivers and Water Resources",
          "The Population",
          "Settlements – Migrations",
          "Rampur: A Village Economy",
          "Globalisation",
          "Food Security",
          "Sustainable Development with Equity",
        ],
      },
      {
        book: "Part II — Contemporary World and India",
        chapters: [
          "The World Between the World Wars 1900–1950",
          "National Liberation Movements in the Colonies",
          "National Movement in India – Partition and Independence",
          "The Making of Independent India's Constitution",
          "Election Process in India",
          "Independent India (The First 30 Years)",
          "Emerging Political Trends 1977–2000",
          "Post-War World and India",
          "Social Movements in Our Times",
          "The Movement for the Formation of Telangana",
        ],
      },
    ],
    Telugu: [
      {
        book: "TS · తెలుగు వాచకం (Telugu Reader)",
        chapters: [
          "దానశీలము",
          "ఎవరి భాష వాళ్లకు వినోదం",
          "వీర తెలంగాణ",
          "కొత్తబాట",
          "గోలకొండ పట్టణము",
          "భిక్ష",
          "జీవనభాష్యం",
          "శతక మధురిమ",
          "నగరగీతం",
          "భాగ్యోదయం",
          "లక్ష్యసిద్ధి",
          "చిన్నప్పుడే",
        ],
      },
      { book: "ఉపవాచకం (Supplementary)", chapters: ["రామాయణం"] },
    ],
    Hindi: [
      {
        book: "हिंदी (Second Language)",
        chapters: [
          "बरसते बादल",
          "ईदगाह",
          "हम भारतवासी",
          "लोकगीत",
          "अंतर्राष्ट्रीय स्तर पर हिंदी",
          "भक्ति पद",
          "स्वराज्य की नींव",
          "दक्षिणी गंगा गोदावरी",
          "नीति दोहे",
          "जल ही जीवन है",
          "धरती के सवाल अंतरिक्ष के जवाब",
        ],
      },
    ],
    English: [
      {
        chapters: [
          "Unit 1: Personality Development",
          "Unit 2: Wit and Humour",
          "Unit 3: Human Relations",
          "Unit 4: Films and Theatre",
          "Unit 5: Biography",
          "Unit 6: Nation and Diversity",
          "Unit 7: Human Rights",
          "Unit 8: Environment",
        ],
      },
    ],
  },
  "Class 9": {
    Mathematics: [
      {
        chapters: [
          "Real Numbers · వాస్తవ సంఖ్యలు",
          "Polynomials and Factorisation · బహుపదులు మరియు కారణాంక విభజన",
          "The Elements of Geometry · జ్యామితీయ మూలాలు",
          "Lines and Angles · రేఖలు మరియు కోణాలు",
          "Coordinate Geometry · నిరూపక జ్యామితి",
          "Linear Equations in Two Variables · రెండు చరరాశులలో రేఖీయ సమీకరణాలు",
          "Triangles · త్రిభుజాలు",
          "Quadrilaterals · చతుర్భుజాలు",
          "Statistics · సాంఖ్యక శాస్త్రం",
          "Surface Areas and Volumes · ఉపరితల వైశాల్యాలు మరియు ఘనపరిమాణాలు",
          "Areas · వైశాల్యాలు",
          "Circles · వృత్తాలు",
          "Geometrical Constructions · జ్యామితీయ నిర్మాణాలు",
          "Probability · సంభావ్యత",
          "Proofs in Mathematics · గణితంలో నిరూపణలు",
        ],
      },
    ],
  },
};

/** Telugu / AP-TS subject name -> the key used by the chapter lists and idea chips. */
export function subjectKey(subject: string): string {
  const m: Record<string, string> = {
    "గణితం": "Mathematics",
    "భౌతిక శాస్త్రం": "Physical Science",
    "రసాయన శాస్త్రం": "Physical Science",
    Chemistry: "Physical Science",
    "జీవ శాస్త్రం": "Biology",
    "సాంఘిక శాస్త్రం": "Social Studies",
    "తెలుగు": "Telugu",
    "హిందీ": "Hindi",
  };
  return m[subject] ?? subject;
}

/** "10వ తరగతి" / "Class 10" -> "Class 10". */
export function classKey(className: string): string {
  if (/inter/i.test(className) || className.includes("ఇంటర్")) return className;
  const n = className.match(/\d+/)?.[0];
  return n ? `Class ${n}` : className;
}

/** Chapter groups for the chosen language + syllabus + class + subject ([] = free text). */
export function lessonChapters(lang: string, syllabus: string, className: string, subject: string): ChapterGroup[] {
  if (lang === "en-IN" && syllabus === "cbse") return cbseChapters(className, subject);
  return A[classKey(className)]?.[subjectKey(subject)] ?? [];
}

/** Option value sent to Claude: "Chapter 3: Polynomials (బహుపదులు)". */
export function chapterValue(name: string, index: number, numbered: boolean): string {
  const [en, te] = name.split(" · ");
  return `${numbered ? `Chapter ${index + 1}: ` : ""}${en}${te ? ` (${te})` : ""}`;
}
