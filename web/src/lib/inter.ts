// Intermediate (11th / 12th, AP BIEAP + TS TSBIE) chapter lists for the lesson
// chapter picker. AP has moved Inter to the NCERT books (one Mathematics and
// one Biology subject); TS keeps the Telugu Academy books (Maths 1A/1B/2A/2B,
// Botany, Zoology). Physics and Chemistry show both. Typed from memory —
// please review against the current books.

import type { ChapterGroup } from "./cbse";

const ap = (book: string, chapters: string[]): ChapterGroup => ({ book: `AP · ${book} (NCERT)`, numbered: true, chapters });
const ts = (book: string, chapters: string[]): ChapterGroup => ({ book: `TS · ${book} (Telugu Academy)`, numbered: true, chapters });

const I: Record<"Inter 1" | "Inter 2", Record<string, ChapterGroup[]>> = {
  "Inter 1": {
    Mathematics: [
      ap("Mathematics – Class 11", [
        "Sets",
        "Relations and Functions",
        "Trigonometric Functions",
        "Complex Numbers and Quadratic Equations",
        "Linear Inequalities",
        "Permutations and Combinations",
        "Binomial Theorem",
        "Sequences and Series",
        "Straight Lines",
        "Conic Sections",
        "Introduction to Three Dimensional Geometry",
        "Limits and Derivatives",
        "Statistics",
        "Probability",
      ]),
    ],
    "Mathematics 1A": [
      ts("Mathematics 1A", [
        "Functions",
        "Mathematical Induction",
        "Matrices",
        "Addition of Vectors",
        "Product of Vectors",
        "Trigonometric Ratios up to Transformations",
        "Trigonometric Equations",
        "Inverse Trigonometric Functions",
        "Hyperbolic Functions",
        "Properties of Triangles",
      ]),
    ],
    "Mathematics 1B": [
      ts("Mathematics 1B", [
        "Locus",
        "Transformation of Axes",
        "The Straight Line",
        "Pair of Straight Lines",
        "Three Dimensional Coordinates",
        "Direction Cosines and Direction Ratios",
        "The Plane",
        "Limits and Continuity",
        "Differentiation",
        "Errors and Approximations",
        "Tangents and Normals",
        "Rate Measure",
        "Rolle's and Lagrange's Theorems",
        "Maxima and Minima",
      ]),
    ],
    Physics: [
      ap("Physics – Class 11", [
        "Units and Measurement",
        "Motion in a Straight Line",
        "Motion in a Plane",
        "Laws of Motion",
        "Work, Energy and Power",
        "System of Particles and Rotational Motion",
        "Gravitation",
        "Mechanical Properties of Solids",
        "Mechanical Properties of Fluids",
        "Thermal Properties of Matter",
        "Thermodynamics",
        "Kinetic Theory",
        "Oscillations",
        "Waves",
      ]),
      ts("Physics – 1st Year", [
        "Physical World",
        "Units and Measurements",
        "Motion in a Straight Line",
        "Motion in a Plane",
        "Laws of Motion",
        "Work, Energy and Power",
        "Systems of Particles and Rotational Motion",
        "Oscillations",
        "Gravitation",
        "Mechanical Properties of Solids",
        "Mechanical Properties of Fluids",
        "Thermal Properties of Matter",
        "Thermodynamics",
        "Kinetic Theory",
      ]),
    ],
    Chemistry: [
      ap("Chemistry – Class 11", [
        "Some Basic Concepts of Chemistry",
        "Structure of Atom",
        "Classification of Elements and Periodicity in Properties",
        "Chemical Bonding and Molecular Structure",
        "Thermodynamics",
        "Equilibrium",
        "Redox Reactions",
        "Organic Chemistry – Some Basic Principles and Techniques",
        "Hydrocarbons",
      ]),
      ts("Chemistry – 1st Year", [
        "Atomic Structure",
        "Classification of Elements and Periodicity in Properties",
        "Chemical Bonding and Molecular Structure",
        "States of Matter: Gases and Liquids",
        "Stoichiometry",
        "Thermodynamics",
        "Chemical Equilibrium and Acids-Bases",
        "Hydrogen and its Compounds",
        "The s-Block Elements",
        "p-Block Elements – Group 13 (Boron Family)",
        "p-Block Elements – Group 14 (Carbon Family)",
        "Environmental Chemistry",
        "Organic Chemistry – Some Basic Principles, Techniques and Hydrocarbons",
      ]),
    ],
    Biology: [
      ap("Biology – Class 11", [
        "The Living World",
        "Biological Classification",
        "Plant Kingdom",
        "Animal Kingdom",
        "Morphology of Flowering Plants",
        "Anatomy of Flowering Plants",
        "Structural Organisation in Animals",
        "Cell: The Unit of Life",
        "Biomolecules",
        "Cell Cycle and Cell Division",
        "Photosynthesis in Higher Plants",
        "Respiration in Plants",
        "Plant Growth and Development",
        "Breathing and Exchange of Gases",
        "Body Fluids and Circulation",
        "Excretory Products and their Elimination",
        "Locomotion and Movement",
        "Neural Control and Coordination",
        "Chemical Coordination and Integration",
      ]),
    ],
    Botany: [
      ts("Botany – 1st Year", [
        "The Living World",
        "Biological Classification",
        "Science of Plants – Botany",
        "Plant Kingdom",
        "Morphology of Flowering Plants",
        "Modes of Reproduction",
        "Sexual Reproduction in Flowering Plants",
        "Taxonomy of Angiosperms",
        "Cell – The Unit of Life",
        "Biomolecules",
        "Cell Cycle and Cell Division",
        "Histology and Anatomy of Flowering Plants",
        "Ecological Adaptations, Succession and Ecological Services",
      ]),
    ],
    Zoology: [
      ts("Zoology – 1st Year", [
        "Zoology – Diversity of Living World",
        "Structural Organisation in Animals",
        "Animal Diversity I – Invertebrate Phyla",
        "Animal Diversity II – Phylum Chordata",
        "Locomotion and Reproduction in Protozoa",
        "Biology in Human Welfare",
        "Type Study of Periplaneta americana (Cockroach)",
        "Ecology and Environment",
      ]),
    ],
  },
  "Inter 2": {
    Mathematics: [
      ap("Mathematics – Class 12", [
        "Relations and Functions",
        "Inverse Trigonometric Functions",
        "Matrices",
        "Determinants",
        "Continuity and Differentiability",
        "Application of Derivatives",
        "Integrals",
        "Application of Integrals",
        "Differential Equations",
        "Vector Algebra",
        "Three Dimensional Geometry",
        "Linear Programming",
        "Probability",
      ]),
    ],
    "Mathematics 2A": [
      ts("Mathematics 2A", [
        "Complex Numbers",
        "De Moivre's Theorem",
        "Quadratic Expressions",
        "Theory of Equations",
        "Permutations and Combinations",
        "Binomial Theorem",
        "Partial Fractions",
        "Measures of Dispersion",
        "Probability",
        "Random Variables and Probability Distributions",
      ]),
    ],
    "Mathematics 2B": [
      ts("Mathematics 2B", [
        "Circle",
        "System of Circles",
        "Parabola",
        "Ellipse",
        "Hyperbola",
        "Integration",
        "Definite Integrals",
        "Differential Equations",
      ]),
    ],
    Physics: [
      ap("Physics – Class 12", [
        "Electric Charges and Fields",
        "Electrostatic Potential and Capacitance",
        "Current Electricity",
        "Moving Charges and Magnetism",
        "Magnetism and Matter",
        "Electromagnetic Induction",
        "Alternating Current",
        "Electromagnetic Waves",
        "Ray Optics and Optical Instruments",
        "Wave Optics",
        "Dual Nature of Radiation and Matter",
        "Atoms",
        "Nuclei",
        "Semiconductor Electronics",
      ]),
      ts("Physics – 2nd Year", [
        "Waves",
        "Ray Optics and Optical Instruments",
        "Wave Optics",
        "Electric Charges and Fields",
        "Electrostatic Potential and Capacitance",
        "Current Electricity",
        "Moving Charges and Magnetism",
        "Magnetism and Matter",
        "Electromagnetic Induction",
        "Alternating Current",
        "Electromagnetic Waves",
        "Dual Nature of Radiation and Matter",
        "Atoms",
        "Nuclei",
        "Semiconductor Electronics",
        "Communication Systems",
      ]),
    ],
    Chemistry: [
      ap("Chemistry – Class 12", [
        "Solutions",
        "Electrochemistry",
        "Chemical Kinetics",
        "The d- and f-Block Elements",
        "Coordination Compounds",
        "Haloalkanes and Haloarenes",
        "Alcohols, Phenols and Ethers",
        "Aldehydes, Ketones and Carboxylic Acids",
        "Amines",
        "Biomolecules",
      ]),
      ts("Chemistry – 2nd Year", [
        "Solid State",
        "Solutions",
        "Electrochemistry and Chemical Kinetics",
        "Surface Chemistry",
        "General Principles of Metallurgy",
        "p-Block Elements (Groups 15–18)",
        "d- and f-Block Elements and Coordination Compounds",
        "Polymers",
        "Biomolecules",
        "Chemistry in Everyday Life",
        "Haloalkanes and Haloarenes",
        "Organic Compounds Containing C, H and O",
        "Organic Compounds Containing Nitrogen",
      ]),
    ],
    Biology: [
      ap("Biology – Class 12", [
        "Sexual Reproduction in Flowering Plants",
        "Human Reproduction",
        "Reproductive Health",
        "Principles of Inheritance and Variation",
        "Molecular Basis of Inheritance",
        "Evolution",
        "Human Health and Disease",
        "Microbes in Human Welfare",
        "Biotechnology: Principles and Processes",
        "Biotechnology and its Applications",
        "Organisms and Populations",
        "Ecosystem",
        "Biodiversity and Conservation",
      ]),
    ],
    Botany: [
      ts("Botany – 2nd Year", [
        "Transport in Plants",
        "Mineral Nutrition",
        "Enzymes",
        "Photosynthesis in Higher Plants",
        "Respiration of Plants",
        "Plant Growth and Development",
        "Bacteria",
        "Viruses",
        "Principles of Inheritance and Variation",
        "Molecular Basis of Inheritance",
        "Biotechnology: Principles and Processes",
        "Biotechnology and its Applications",
        "Strategies for Enhancement in Food Production",
        "Microbes in Human Welfare",
      ]),
    ],
    Zoology: [
      ts("Zoology – 2nd Year", [
        "Human Anatomy and Physiology I – Digestion; Breathing and Exchange of Gases",
        "Human Anatomy and Physiology II – Body Fluids and Circulation; Excretion",
        "Human Anatomy and Physiology III – Muscular and Skeletal System; Neural Control",
        "Human Anatomy and Physiology IV – Endocrine System; Immune System",
        "Human Reproduction",
        "Genetics",
        "Organic Evolution",
        "Applied Biology",
      ]),
    ],
  },
};

/** "Inter 1st Year" / "ఇంటర్ 2వ సంవత్సరం" -> "Inter 1" | "Inter 2" | null. */
export function interYear(className: string): "Inter 1" | "Inter 2" | null {
  if (!/inter/i.test(className) && !className.includes("ఇంటర్")) return null;
  return /2/.test(className) ? "Inter 2" : "Inter 1";
}

// Subjects offered for Inter (English names; Telugu labels map onto them).
const SUBJECTS_EN = {
  "Inter 1": ["Mathematics", "Mathematics 1A", "Mathematics 1B", "Physics", "Chemistry", "Biology", "Botany", "Zoology", "English", "Telugu", "Hindi"],
  "Inter 2": ["Mathematics", "Mathematics 2A", "Mathematics 2B", "Physics", "Chemistry", "Biology", "Botany", "Zoology", "English", "Telugu", "Hindi"],
} as const;
const TE: Record<string, string> = {
  Mathematics: "గణితం (AP)",
  "Mathematics 1A": "గణితం 1A",
  "Mathematics 1B": "గణితం 1B",
  "Mathematics 2A": "గణితం 2A",
  "Mathematics 2B": "గణితం 2B",
  Physics: "భౌతిక శాస్త్రం",
  Chemistry: "రసాయన శాస్త్రం",
  Biology: "జీవ శాస్త్రం (AP)",
  Botany: "వృక్ష శాస్త్రం",
  Zoology: "జంతు శాస్త్రం",
  English: "English",
  Telugu: "తెలుగు",
  Hindi: "హిందీ",
};
const FROM_TE: Record<string, string> = Object.fromEntries(Object.entries(TE).map(([en, te]) => [te, en]));

export function interSubjects(year: "Inter 1" | "Inter 2", lang: string): string[] {
  const list = SUBJECTS_EN[year].map((s) => (s === "Mathematics" ? "Mathematics (AP)" : s === "Biology" ? "Biology (AP)" : s));
  return lang === "te-IN" ? SUBJECTS_EN[year].map((s) => TE[s] ?? s) : list;
}

/** Inter subject label (English or Telugu) -> data key. */
export function interSubjectKey(subject: string): string {
  const s = FROM_TE[subject] ?? subject;
  return s.replace(/ \(AP\)$/, "");
}

export function interChapters(className: string, subject: string): ChapterGroup[] {
  const year = interYear(className);
  return year ? I[year][interSubjectKey(subject)] ?? [] : [];
}
