// AP / TS SSC (SCERT state syllabus) chapter lists for the lesson chapter
// picker — used for English-medium "AP / TS SSC" and for Telugu lessons.
// Typed from the SCERT textbooks' contents pages; review against the current
// books (AP has been moving to NCERT-based books — CBSE lists may fit there).
// A chapter written "English · తెలుగు" shows both names.
// Language books differ between AP and TS, so their groups are prefixed
// "AP ·" / "TS ·". Class 9 Telugu/Hindi/Science/Social + AP Class 10 Telugu were taken from
// public guide-site lesson indexes (Dec 2026) — check against the books.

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
      { book: "TS · ఉపవాచకం (Supplementary)", chapters: ["రామాయణం"] },
      {
        book: "AP · తెలుగు (First Language)",
        chapters: [
          "ప్రత్యక్ష దైవాలు",
          "బతుకు గంప",
          "శతక మాధుర్యం",
          "ఉపన్యాస కళ",
          "జలియన్ వాలా బాగ్",
          "ప్రకృతి సందేశం",
          "చేజారిన బాల్యం",
          "జీవని",
          "రాజధర్మం",
          "కన్యాశుల్కం",
          "యుద్ధ విజేత",
          "సూక్తి సుధ",
        ],
      },
      {
        book: "AP · ఉపవాచకం రామాయణం (Supplementary)",
        chapters: ["బాలకాండ", "అయోధ్యాకాండ", "అరణ్యకాండ", "కిష్కింధాకాండ", "సుందరకాండ", "యుద్ధకాండ"],
      },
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
        book: "AP · Mathematics (new, NCERT-based)",
        numbered: true,
        chapters: [
          "Number Systems · సంఖ్యా వ్యవస్థలు",
          "Polynomials · బహుపదులు",
          "Coordinate Geometry · నిరూపక జ్యామితి",
          "Linear Equations in Two Variables · రెండు చరరాశులలో రేఖీయ సమీకరణాలు",
          "Introduction to Euclid's Geometry · యూక్లిడ్ జ్యామితికి పరిచయం",
          "Lines and Angles · రేఖలు మరియు కోణాలు",
          "Triangles · త్రిభుజాలు",
          "Quadrilaterals · చతుర్భుజాలు",
          "Circles · వృత్తాలు",
          "Heron's Formula · హెరాన్ సూత్రం",
          "Surface Areas and Volumes · ఉపరితల వైశాల్యాలు మరియు ఘనపరిమాణాలు",
          "Statistics · సాంఖ్యక శాస్త్రం",
        ],
      },
      {
        book: "TS · Mathematics",
        numbered: true,
        chapters: [
          "Real Numbers · వాస్తవ సంఖ్యలు",
          "Polynomials and Factorisation · బహుపదులు మరియు కారణాంక విభజన",
          "The Elements of Geometry · జ్యామితీయ మూలాలు",
          "Lines and Angles · సరళ రేఖలు మరియు కోణములు",
          "Coordinate Geometry · నిరూపక జ్యామితి",
          "Linear Equations in Two Variables · రెండు చరరాశులలో రేఖీయ సమీకరణాలు",
          "Triangles · త్రిభుజాలు",
          "Quadrilaterals · చతుర్భుజాలు",
          "Statistics · సాంఖ్యక శాస్త్రము",
          "Surface Areas and Volumes · ఉపరితల వైశాల్యములు మరియు ఘనపరిమాణములు",
          "Areas · వైశాల్యాలు",
          "Circles · వృత్తాలు",
          "Geometrical Constructions · జ్యామితీయ నిర్మాణాలు",
          "Probability · సంభావ్యత",
          "Proofs in Mathematics · గణితములో నిరూపణలు",
        ],
      },
    ],
    "Physical Science": [
      {
        book: "AP · Physical Science",
        chapters: [
          "Motion · చలనం",
          "Laws of Motion · గమన నియమాలు",
          "Is Matter Pure? · మన చుట్టూ ఉన్న పదార్థం శుద్ధమేనా?",
          "Atoms and Molecules · పరమాణువులు-అణువులు",
          "What is inside the Atom? · పరమాణువులో ఏముంది?",
          "Chemical Reactions and Equations · రసాయన చర్యలు – సమీకరణాలు",
          "Reflection of Light at Curved Surfaces · వక్రతలాల వద్ద కాంతి పరావర్తనం",
          "Gravitation · గురుత్వాకర్షణ",
          "Floating Bodies · తేలియాడే వస్తువులు",
          "Work and Energy · పని మరియు శక్తి",
          "Sound · ధ్వని",
          "Units and Graphs · ప్రమాణాలు మరియు గ్రాఫులు",
        ],
      },
      {
        book: "TS · Physical Science",
        chapters: [
          "Matter Around Us",
          "Motion",
          "Laws of Motion",
          "Refraction of Light at Plane Surfaces",
          "Gravitation",
          "Is Matter Pure?",
          "Atoms and Molecules and Chemical Reactions",
          "Floating Bodies",
          "What is Inside the Atom?",
          "Work and Energy",
          "Heat",
          "Sound",
        ],
      },
    ],
    Biology: [
      {
        book: "AP / TS · Biology",
        chapters: [
          "Cell – its Structure and Functions · కణ నిర్మాణం – విధులు",
          "Plant Tissues · వృక్ష కణజాలం",
          "Animal Tissues · జంతు కణజాలం",
          "Movement of Materials Across the Cell Membrane · ప్లాస్మా పొర గుండా పదార్థాల కదలిక",
          "Diversity in Living Organisms · జీవులలో వైవిధ్యం",
          "Sense Organs · జ్ఞానేంద్రియాలు",
          "Animal Behaviour · జంతువులలో ప్రవర్తన",
          "Challenges in Improving Agricultural Products · వ్యవసాయోత్పత్తుల పెంపుదల – మన ముందున్న సవాళ్లు",
          "Adaptations in Different Ecosystems · వివిధ ఆవరణ వ్యవస్థలలో అనుకూలనాలు",
          "Soil Pollution · నేల కాలుష్యం",
          "Bio-Geo-Chemical Cycles · జీవ భౌగోళిక రసాయనిక వలయాలు",
        ],
      },
    ],
    "Social Studies": [
      {
        book: "AP · Geography – Contemporary India I",
        chapters: [
          "India – Size and Location · భారతదేశం – పరిమాణం మరియు ఉనికి",
          "Physical Features of India · భారతదేశ భౌగోళిక స్వరూపాలు",
          "Drainage · నీటిపారుదల",
          "Climate · శీతోష్ణస్థితి",
          "Natural Vegetation and Wildlife · సహజ వృక్ష సంపద మరియు వన్యప్రాణులు",
          "Population · జనాభా",
        ],
      },
      {
        book: "AP · History – India and the Contemporary World I",
        chapters: [
          "The French Revolution · ఫ్రెంచి విప్లవం",
          "Socialism in Europe and the Russian Revolution · ఐరోపాలో సామ్యవాదం, రష్యా విప్లవం",
          "Nazism and the Rise of Hitler · నాజిజం – హిట్లర్ ఉన్నతి",
          "Forest Society and Colonialism · అటవీ సమాజం, వలసవాదం",
          "Pastoralists in the Modern World · ఆధునిక ప్రపంచంలో పశుపోషకులు",
        ],
      },
      {
        book: "AP · Political Science – Democratic Politics I",
        chapters: [
          "What is Democracy? Why Democracy? · ప్రజాస్వామ్యం అంటే ఏమిటి? ప్రజాస్వామ్యం ఎందుకు?",
          "Constitutional Design · రాజ్యాంగ రూపకల్పన",
          "Electoral Politics · ఎన్నికల రాజకీయాలు",
          "Working of Institutions · సంస్థల పనితీరు",
          "Democratic Rights · ప్రజాస్వామ్య హక్కులు",
        ],
      },
      {
        book: "AP · Economics",
        chapters: [
          "The Story of Village Palampur · పాలంపూర్ గ్రామ కథ",
          "People as Resource · వనరుగా ప్రజలు",
          "Poverty as a Challenge · ఒక సవాలుగా పేదరికం",
          "Food Security in India · భారత దేశంలో ఆహార భద్రత",
        ],
      },
      {
        book: "TS · Social Studies",
        chapters: [
          "Our Earth · భూమి – మనం",
          "The Natural Realms of the Earth – Lithosphere · భూమి – ఆవరణములు",
          "Hydrosphere · జలావరణం",
          "Atmosphere · వాతావరణం",
          "Biosphere · జీవావరణం",
          "Agriculture in India · భారతదేశంలో వ్యవసాయం",
          "Industries in India · భారతదేశంలో పరిశ్రమలు",
          "Service Activities in India · భారతదేశంలో సేవా కార్యకలాపాలు",
          "Credit in the Financial System · ద్రవ్య వ్యవస్థ – ఋణం",
          "Prices and Cost of Living · ధరలు – జీవనవ్యయం",
          "The Government Budget and Taxation · ప్రభుత్వ బడ్జెట్ – పన్నులు",
          "Democratic and Nationalist Revolutions",
          "Industrialisation and Social Change · పారిశ్రామికీకరణ, సామాజిక మార్పు",
          "Social Protest Movements · సామాజిక నిరసనోద్యమాలు",
          "Colonialism in Latin America, Asia and Africa · లాటిన్ అమెరికా, ఆసియా, ఆఫ్రికాలలో వలసవాదం",
          "Impact of Colonialism in India · భారతదేశంపై వలసవాద ప్రభావం",
          "Expansion of Democracy · విస్తరిస్తున్న ప్రజాస్వామ్యం",
          "Democracy: An Evolving Idea · ప్రజాస్వామ్యం – రూపుదిద్దుకుంటున్న భావన",
          "Human Rights and Fundamental Rights · మానవహక్కులు, ప్రాథమిక హక్కులు",
          "Women Protection Acts · మహిళా రక్షణ చట్టాలు",
          "Disaster Management · విపత్తుల నిర్వహణ",
          "Traffic Education · రోడ్డు భద్రతా విద్య",
        ],
      },
    ],
    Telugu: [
      {
        book: "AP · పద్యభాగం (Poetry)",
        chapters: ["ధర్మబోధ", "చైతన్యం", "హరివిల్లు", "ఆత్మకథ", "స్నేహం", "తీర్పు", "మాట మహిమ"],
      },
      {
        book: "AP · గద్యభాగం (Prose)",
        chapters: ["ఇల్లలకగానే", "రంగస్థలం", "ప్రియమైన నాన్నకు", "ఆశావాది", "ఏ దేశమేగినా", "నా చదువు", "ఆకుపచ్చశోకం"],
      },
      {
        book: "TS · తెలుగు వాచకం (Telugu Reader)",
        chapters: [
          "ధర్మార్జునులు",
          "నేనెరిగిన బూర్గుల",
          "వలసకూలీ",
          "రంగాచార్యతో ముఖాముఖి",
          "శతక మధురిమ",
          "దీక్షకు సిద్ధంకండి",
          "చెలిమి",
          "ఉద్యమ స్ఫూర్తి",
          "కోరస్",
          "వాగ్భూషణం",
          "వాయసం",
          "తీయని పలకరింపు",
        ],
      },
      {
        book: "TS · ఉపవాచకం (Supplementary)",
        chapters: [
          "కుంరం భీం",
          "సురవరం ప్రతాపరెడ్డి",
          "కాళోజి",
          "ఆచార్య కొత్తపల్లి జయశంకర్",
          "స్వామి వివేకానంద",
          "నేను… సావిత్రిబాయిని",
        ],
      },
    ],
    Hindi: [
      {
        book: "AP · स्पर्श भाग 1 (Sparsh)",
        chapters: [
          "दुःख का अधिकार",
          "एवरेस्ट : मेरी शिखर यात्रा",
          "तुम कब जाओगे, अतिथि",
          "वैज्ञानिक चेतना के वाहक, चंद्रशेखर वेंकट रामन्",
          "शुक्रतारे के समान",
          "रैदास के पद",
          "रहीम के दोहे",
          "गीत-अगीत",
          "अग्नि पथ",
          "नए इलाके में, खुशबू रचते हैं हाथ",
        ],
      },
      {
        book: "AP · संचयन भाग 1 (Sanchayan)",
        chapters: ["गिल्लू", "स्मृति", "कल्लू कुम्हार की उनाकोटी", "मेरा छोटा-सा निजी पुस्तकालय"],
      },
      {
        book: "TS · हिंदी (Second Language)",
        chapters: [
          "जिस देश में गंगा बहती है",
          "गाने वाली चिड़िया",
          "बदलें अपनी सोच",
          "प्रकृति की सीख",
          "फुटबॉल",
          "बेटी के नाम पत्र",
          "मेरा जीवन",
          "यक्ष प्रश्न",
          "रमज़ान",
          "अमर वाणी",
          "सुनीता विलियम्स",
          "जागो ग्राहक जागो!",
        ],
      },
      {
        book: "TS · उपवाचक (Supplementary)",
        chapters: ["तारे ज़मीं पर", "सम्मक्का-सारक्का जातरा", "बुद्धिमान बालक", "अपना स्थान स्वयं बनायें"],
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
