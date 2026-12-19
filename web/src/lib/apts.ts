// AP / TS SSC (SCERT state syllabus) chapter lists for the lesson chapter
// picker — used for English-medium "AP / TS SSC" and for Telugu lessons.
// Typed from the SCERT textbooks' contents pages; review against the current
// books (AP has been moving to NCERT-based books — CBSE lists may fit there).
// A chapter written "English · తెలుగు" shows both names.
// Language books differ between AP and TS, so their groups are prefixed
// "AP ·" / "TS ·". Class 9 Telugu/Hindi/Science/Social + AP Class 10 Telugu were taken from
// public guide-site lesson indexes (Dec 2026) — check against the books.

import { cbseChapters, type ChapterGroup } from "./cbse";
import { interChapters, interSubjectKey, interYear } from "./inter";

/** AP's new English books are the NCERT ones — reuse the CBSE lists, prefixed "AP ·". */
function apBooks(className: string, subject: string): ChapterGroup[] {
  return cbseChapters(className, subject).map((g) => ({ ...g, book: `AP · ${g.book ?? subject}` }));
}

// AP's new NCERT-based Science books (one book covers physics, chemistry and
// biology, so it is offered under both Physical Science and Biology).
// Telugu names are translations — check against the Telugu-medium books.
const AP_SCIENCE_10: ChapterGroup = {
  book: "AP · Science (new, NCERT-based)",
  numbered: true,
  chapters: [
    "Chemical Reactions and Equations · రసాయన చర్యలు మరియు సమీకరణాలు",
    "Acids, Bases and Salts · ఆమ్లాలు, క్షారాలు మరియు లవణాలు",
    "Metals and Non-metals · లోహాలు మరియు అలోహాలు",
    "Carbon and its Compounds · కార్బన్ మరియు దాని సమ్మేళనాలు",
    "Life Processes · జీవ ప్రక్రియలు",
    "Control and Coordination · నియంత్రణ మరియు సమన్వయం",
    "How do Organisms Reproduce? · జీవులు ఎలా ప్రత్యుత్పత్తి జరుపుతాయి?",
    "Heredity · అనువంశికత",
    "Light – Reflection and Refraction · కాంతి – పరావర్తనం మరియు వక్రీభవనం",
    "The Human Eye and the Colourful World · మానవ నేత్రం మరియు రంగుల ప్రపంచం",
    "Electricity · విద్యుత్",
    "Magnetic Effects of Electric Current · విద్యుత్ ప్రవాహం యొక్క అయస్కాంత ఫలితాలు",
    "Our Environment · మన పర్యావరణం",
  ],
};

const AP_SCIENCE_9: ChapterGroup = {
  book: "AP · Science (new, NCERT-based)",
  numbered: true,
  chapters: [
    "Matter in Our Surroundings · మన చుట్టూ ఉన్న పదార్థం",
    "Is Matter Around Us Pure? · మన చుట్టూ ఉన్న పదార్థం స్వచ్ఛమైనదేనా?",
    "Atoms and Molecules · పరమాణువులు మరియు అణువులు",
    "Structure of the Atom · పరమాణు నిర్మాణం",
    "The Fundamental Unit of Life · జీవం యొక్క ప్రాథమిక ప్రమాణం",
    "Tissues · కణజాలాలు",
    "Motion · చలనం",
    "Force and Laws of Motion · బలం మరియు గమన నియమాలు",
    "Gravitation · గురుత్వాకర్షణ",
    "Work and Energy · పని మరియు శక్తి",
    "Sound · ధ్వని",
    "Improvement in Food Resources · ఆహార వనరుల అభివృద్ధి",
  ],
};

const A: Record<string, Record<string, ChapterGroup[]>> = {
  "Class 10": {
    Mathematics: [
      {
        book: "AP · Mathematics (new, NCERT-based)",
        numbered: true,
        chapters: [
          "Real Numbers · వాస్తవ సంఖ్యలు",
          "Polynomials · బహుపదులు",
          "Pair of Linear Equations in Two Variables · రెండు చరరాశులలో రేఖీయ సమీకరణాల జత",
          "Quadratic Equations · వర్గ సమీకరణాలు",
          "Arithmetic Progressions · అంకశ్రేఢులు",
          "Triangles · త్రిభుజాలు",
          "Coordinate Geometry · నిరూపక జ్యామితి",
          "Introduction to Trigonometry · త్రికోణమితికి పరిచయం",
          "Some Applications of Trigonometry · త్రికోణమితి యొక్క కొన్ని అనువర్తనాలు",
          "Circles · వృత్తాలు",
          "Areas Related to Circles · వృత్తాలకు సంబంధించిన వైశాల్యాలు",
          "Surface Areas and Volumes · ఉపరితల వైశాల్యాలు మరియు ఘనపరిమాణాలు",
          "Statistics · సాంఖ్యక శాస్త్రం",
          "Probability · సంభావ్యత",
        ],
      },
      {
        book: "TS · Mathematics",
        numbered: true,
        chapters: [
          "Real Numbers · వాస్తవ సంఖ్యలు",
          "Sets · సమితులు",
          "Polynomials · బహుపదులు",
          "Pair of Linear Equations in Two Variables · రెండు చరరాశులలో రేఖీయ సమీకరణాల జత",
          "Quadratic Equations · వర్గ సమీకరణాలు",
          "Progressions · శ్రేఢులు",
          "Coordinate Geometry · నిరూపక రేఖాగణితం",
          "Similar Triangles · సరూప త్రిభుజాలు",
          "Tangents and Secants to a Circle · వృత్తాలకు స్పర్శరేఖలు మరియు ఛేదనరేఖలు",
          "Mensuration · క్షేత్రమితి",
          "Trigonometry · త్రికోణమితి",
          "Applications of Trigonometry · త్రికోణమితి అనువర్తనాలు",
          "Probability · సంభావ్యత",
          "Statistics · సాంఖ్యకశాస్త్రం",
        ],
      },
    ],
    "Physical Science": [
      AP_SCIENCE_10,
      {
        book: "TS · Physical Science",
        numbered: true,
        chapters: [
          "Reflection of Light at Curved Surfaces · వక్రతలాల వద్ద కాంతి పరావర్తనం",
          "Chemical Equations · రసాయన సమీకరణాలు",
          "Acids, Bases and Salts · ఆమ్లాలు, క్షారాలు మరియు లవణాలు",
          "Refraction of Light at Curved Surfaces · వక్రతలాల వద్ద కాంతి వక్రీభవనం",
          "Human Eye and Colourful World · మానవుని కన్ను – రంగుల ప్రపంచం",
          "Structure of Atom · పరమాణు నిర్మాణం",
          "Classification of Elements – The Periodic Table · మూలకాల వర్గీకరణ – ఆవర్తన పట్టిక",
          "Chemical Bonding · రసాయన బంధం",
          "Electric Current · విద్యుత్ ప్రవాహం",
          "Electromagnetism · విద్యుదయస్కాంతత్వం",
          "Principles of Metallurgy · లోహ సంగ్రహణ శాస్త్ర సూత్రాలు",
          "Carbon and its Compounds · కార్బన్ మరియు దాని సమ్మేళనాలు",
        ],
      },
    ],
    Biology: [
      AP_SCIENCE_10,
      {
        book: "TS · Biology",
        numbered: true,
        chapters: [
          "Nutrition – Food Supplying System · పోషణ – ఆహార సరఫరా వ్యవస్థ",
          "Respiration – The Energy Releasing System · శ్వాసక్రియ – శక్తి ఉత్పాదక వ్యవస్థ",
          "Transportation – The Circulatory System · ప్రసరణ – పదార్థ రవాణా వ్యవస్థ",
          "Excretion – The Wastage Disposing System · విసర్జన – వ్యర్థాల తొలగింపు వ్యవస్థ",
          "Coordination – The Linking System · నియంత్రణ – సమన్వయ వ్యవస్థ",
          "Reproduction – The Generating System · ప్రత్యుత్పత్తి – పునరుత్పాదక వ్యవస్థ",
          "Coordination in Life Processes · జీవక్రియలలో సమన్వయం",
          "Heredity · అనువంశికత – తరతరాలలో వైవిధ్యాలు",
          "Our Environment · మన పర్యావరణం – మన బాధ్యత",
          "Natural Resources · సహజ వనరులు",
        ],
      },
    ],
    "Social Studies": [
      {
        book: "AP · History – India and the Contemporary World II",
        chapters: [
          "The Rise of Nationalism in Europe · ఐరోపాలో జాతీయవాదం-పురోగతి",
          "Nationalism in India · భారతదేశంలో జాతీయవాదం",
          "The Making of a Global World · విశ్వవ్యాప్త ప్రపంచం రూపుదిద్దుకోవడం",
          "The Age of Industrialisation · పారిశ్రామిక యుగం",
          "Print Culture and the Modern World · ముద్రణా సంస్కృతి – ఆధునిక ప్రపంచం",
        ],
      },
      {
        book: "AP · Geography – Contemporary India II",
        chapters: [
          "Resources and Development · వనరులు మరియు అభివృద్ధి",
          "Forest and Wildlife Resources · అటవీ మరియు వన్యప్రాణుల వనరులు",
          "Water Resources · జలవనరులు",
          "Agriculture · వ్యవసాయం",
          "Minerals and Energy Resources · ఖనిజాలు మరియు శక్తివనరులు",
          "Manufacturing Industries · ఉత్పాదక పరిశ్రమలు",
          "Lifelines of National Economy · జాతీయ ఆర్థిక వ్యవస్థ జీవనాడులు",
        ],
      },
      {
        book: "AP · Political Science – Democratic Politics II",
        chapters: [
          "Power Sharing · అధికార విభజన",
          "Federalism · సమాఖ్యవాదం",
          "Gender, Religion and Caste · లింగం, మతం మరియు కులం",
          "Political Parties · రాజకీయ పార్టీలు",
          "Outcomes of Democracy · ప్రజాస్వామ్య ఫలితాలు",
        ],
      },
      {
        book: "AP · Economics – Understanding Economic Development",
        chapters: [
          "Development · అభివృద్ధి",
          "Sectors of the Indian Economy · భారతదేశ ఆర్థిక వ్యవస్థ రంగాలు",
          "Money and Credit · ద్రవ్యం మరియు పరపతి",
          "Globalisation and the Indian Economy · ప్రపంచీకరణ మరియు భారతదేశ ఆర్థిక వ్యవస్థ",
          "Consumer Rights · వినియోగదారుని హక్కులు",
        ],
      },
      {
        book: "TS · Part I — Resources, Development and Equity",
        chapters: [
          "India: Relief Features · భారతదేశం: భౌగోళిక స్వరూపాలు",
          "Ideas of Development · అభివృద్ధి భావనలు",
          "Production and Employment · ఉత్పత్తి, ఉపాధి",
          "Climate of India · భారతదేశ శీతోష్ణస్థితి",
          "Indian Rivers and Water Resources · భారతదేశ నదులు, నీటి వనరులు",
          "The Population · జనాభా",
          "Settlements – Migrations · నివాస ప్రాంతాలు – వలసలు",
          "Rampur: A Village Economy · రాంపురం: గ్రామ ఆర్థిక వ్యవస్థ",
          "Globalisation · ప్రపంచీకరణ",
          "Food Security · ఆహార భద్రత",
          "Sustainable Development with Equity · సమానత – సుస్థిర అభివృద్ధి",
        ],
      },
      {
        book: "TS · Part II — Contemporary World and India",
        chapters: [
          "The World Between the World Wars 1900–1950 · ప్రపంచ యుద్ధాల మధ్య ప్రపంచం 1900–1950",
          "National Liberation Movements in the Colonies · వలస పాలిత ప్రాంతాలలో జాతి విముక్తి ఉద్యమాలు",
          "National Movement in India – Partition and Independence · భారతదేశ జాతీయోద్యమం – దేశ విభజన, స్వాతంత్ర్యం",
          "The Making of Independent India's Constitution · స్వతంత్ర భారత రాజ్యాంగ నిర్మాణం",
          "Election Process in India · భారతదేశంలో ఎన్నికల ప్రక్రియ",
          "Independent India (The First 30 Years) · స్వతంత్ర భారతదేశం (మొదటి ముప్ఫై సంవత్సరాలు)",
          "Emerging Political Trends 1977–2000 · రాజకీయ ధోరణుల ఆవిర్భావం 1977–2000",
          "Post-War World and India · యుద్ధానంతర ప్రపంచం, భారతదేశం",
          "Social Movements in Our Times · సమకాలీన సామాజిక ఉద్యమాలు",
          "The Movement for the Formation of Telangana · తెలంగాణ రాష్ట్ర ఏర్పాటు ఉద్యమం",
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
      // AP's new Hindi (second language) = NCERT Course B: Sparsh 2 + Sanchayan 2.
      ...apBooks("Class 10", "Hindi")
        .filter((g) => g.book?.includes("Course B"))
        .map((g) => ({ ...g, book: g.book!.replace("Course B · ", "") })),
      {
        book: "TS · हिंदी (Second Language)",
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
      ...apBooks("Class 10", "English"),
      {
        book: "TS · English (units)",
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
    English: [
      ...apBooks("Class 9", "English"),
      {
        book: "TS · English (units)",
        chapters: [
          "Unit 1: Humour",
          "Unit 2: Games and Sports",
          "Unit 3: School Life",
          "Unit 4: Environment",
          "Unit 5: Disasters",
          "Unit 6: Freedom",
        ],
      },
    ],
    "Physical Science": [
      AP_SCIENCE_9,
      {
        book: "AP · Physical Science (old syllabus)",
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
      AP_SCIENCE_9,
      {
        book: "TS · Biology (also AP old syllabus)",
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

// Classes 6–8. AP uses the NCERT books there (added in lessonChapters from
// the CBSE lists); these are the TS state books. One "Science" book in
// Classes 6–7 is offered under both Physical Science and Biology.
const TS_SCIENCE_6: ChapterGroup = {
  book: "TS · Science",
  numbered: true,
  chapters: [
    "Our Food",
    "Playing with Magnets",
    "Rain: Where Does it Come From?",
    "What Do Animals Eat?",
    "Materials and Things",
    "Habitat",
    "Separation of Substances",
    "Fibre to Fabric",
    "Plants: Parts and Functions",
    "Changes Around Us",
    "Water in Our Life",
    "Simple Electric Circuits",
    "Learning How to Measure",
    "Movements in Animals",
    "Light, Shadows and Images",
    "Living and Non Living",
  ],
};
const TS_SCIENCE_7: ChapterGroup = {
  book: "TS · Science",
  numbered: true,
  chapters: [
    "Food Components",
    "Acids and Bases",
    "Silk – Wool",
    "Motion and Time",
    "Heat – Measurement",
    "Weather and Climate",
    "Electricity: Current and its Effects",
    "Air, Winds and Cyclones",
    "Reflection of Light",
    "Nutrition in Plants",
    "Respiration in Organisms",
    "Reproduction in Plants",
    "Seed Dispersal",
    "Water: Too Little to Waste",
    "Soil: Our Life",
    "Forest: Our Life",
    "Changes Around Us",
  ],
};

A["Class 6"] = {
  Mathematics: [
    {
      book: "TS · Mathematics",
      numbered: true,
      chapters: [
        "Knowing Our Numbers",
        "Whole Numbers",
        "Playing with Numbers",
        "Basic Geometrical Ideas",
        "Measures of Lines and Angles",
        "Integers",
        "Fractions and Decimals",
        "Data Handling",
        "Introduction to Algebra",
        "Perimeter and Area",
        "Ratio and Proportion",
        "Symmetry",
        "Practical Geometry",
        "Understanding 3D and 2D Shapes",
      ],
    },
  ],
  "Physical Science": [TS_SCIENCE_6],
  Biology: [TS_SCIENCE_6],
};

A["Class 7"] = {
  "Physical Science": [TS_SCIENCE_7],
  Biology: [TS_SCIENCE_7],
  "Social Studies": [
    {
      book: "TS · Social Studies",
      numbered: true,
      chapters: [
        "Reading Maps of Different Kinds",
        "Rain and Rivers",
        "Tanks and Ground Water",
        "Oceans and Fishing",
        "Europe",
        "Africa",
        "Handicrafts and Handlooms",
        "Industrial Revolution",
        "Production in a Factory: A Paper Mill",
        "Importance of Transport System",
        "New Kings and Kingdoms",
        "The Kakatiyas: Emergence of a Regional Kingdom",
        "The Kings of Vijayanagara",
        "Mughal Empire",
        "Establishment of British Empire in India",
        "Making of Laws in the State Assembly",
        "Implementation of Laws in the District",
        "Caste Discrimination and the Struggle for Equalities",
        "Livelihood and Struggles of Urban Workers",
        "Folk Religion",
        "Devotional Paths to the Divine",
        "Rulers and Buildings",
      ],
    },
  ],
};

A["Class 8"] = {
  "Physical Science": [
    {
      book: "TS · Physical Science",
      numbered: true,
      chapters: [
        "Force",
        "Friction",
        "Matter Around Us",
        "Synthetic Fibres and Plastics",
        "Metals and Non-Metals",
        "Reflection of Light at Plane Surfaces",
        "Coal and Petroleum",
        "Combustion, Fuels and Flame",
        "Electrical Conductivity of Liquids",
        "Some Natural Phenomena",
        "Stars and the Solar System",
        "Graphs of Motion",
      ],
    },
  ],
  Biology: [
    {
      book: "TS · Biology",
      numbered: true,
      chapters: [
        "What is Science?",
        "Cell: The Basic Unit of Life",
        "The World of Microorganisms",
        "Reproduction in Animals",
        "The Age of Adolescence",
        "Biodiversity and its Conservation",
        "Different Ecosystems",
        "Production of Food from Plants",
        "Production of Food from Animals",
        "Not for Breathing, Not for Drinking",
        "Why Do We Fall Ill?",
      ],
    },
  ],
  "Social Studies": [
    {
      book: "TS · Social Studies",
      numbered: true,
      chapters: [
        "Reading and Analysis of Maps",
        "Energy from the Sun",
        "Earth Movements and Seasons",
        "The Polar Regions",
        "Forests: Using and Protecting",
        "Minerals and Mining",
        "Money and Banking",
        "Impact of Technology on Livelihoods",
        "Public Health and the Government",
        "Landlords and Tenants under the British and the Nizam",
        "National Movement: The Early Phase 1885–1919 and The Last Phase 1919–1947",
        "Freedom Movement in Hyderabad State",
        "The Indian Constitution",
        "Parliament and Central Government",
        "Law and Justice: A Case Study",
        "Abolition of Zamindari System",
        "Understanding Poverty",
        "Rights Approach to Development",
        "Social and Religious Reform Movements",
        "Understanding Secularism",
        "Performing Arts and Artistes in Modern Times",
        "Film and Print Media",
        "Sports: Nationalism and Commerce",
        "Disaster Management",
      ],
    },
  ],
};

// Classes 6–8 languages + TS Class 6 Social (public study-material indexes,
// Dec 2026). AP English 6–8 uses Honeysuckle / Honeycomb / Honeydew (not Poorvi).
const L = (book: string, chapters: string[]): ChapterGroup => ({ book, chapters });
Object.assign(A["Class 6"], {
  "Social Studies": [
    {
      book: "TS · Social Studies",
      numbered: true,
      chapters: [
        "Reading and Making Maps",
        "Globe – A Model of the Earth",
        "Land Forms",
        "Penamakuru – A Village in the Krishna Delta",
        "Dokur – A Village on the Plateau",
        "Penugolu – A Village on the Hills",
        "From Gathering Food to Growing Food – The Earliest People",
        "Agriculture in Our Times",
        "Trade in Agricultural Produce",
        "Community Decision-Making in a Tribe",
        "Emergence of Kingdoms and Republics",
        "First Empires",
        "Democratic Government",
        "Village Panchayats",
        "Local Self-Government in Urban Areas",
        "Diversity in Our Society",
        "Towards Gender Equality",
        "Religion and Society in Early Times",
        "Devotion and Love towards God",
        "Language, Writing and Great Books",
        "Sculptures and Buildings",
        "Greenery in Telangana",
      ],
    },
  ],
  English: [
    L("AP · Honeysuckle – Prose", ["Who Did Patrick's Homework?", "How the Dog Found Himself a New Master", "Taro's Reward",
      "An Indian American Woman in Space", "A Different Kind of School", "Who I Am", "Fair Play", "The Banyan Tree"]),
    L("AP · Honeysuckle – Poems", ["A House, A Home", "The Kite", "The Quarrel", "Beauty", "Where Do All the Teachers Go?",
      "The Wonderful Words", "Vocation"]),
    L("AP · A Pact with the Sun", ["A Tale of Two Birds", "The Friendly Mongoose", "The Shepherd's Treasure", "Tansen",
      "The Monkey and the Crocodile", "The Wonder Called Sleep", "A Pact with the Sun"]),
    L("TS · English (units)", [
      "Unit 1: Peace and Harmony · I Want Peace · Grand Contest in the Forest",
      "Unit 2: Telangana, the Pride of the People · In the Bazaars of Hyderabad · Bammera Pothana",
      "Unit 3: What Can a Dollar and Eleven Cents Do? · A Nation's Strength · Wilma Rudolph",
      "Unit 4: An Adventure · The Naughty Boy · Tanaji Malusare",
      "Unit 5: Plant a Tree · If a Tree Could Talk · Children, Speak Up!",
      "Unit 6: Rip Van Winkle · My Shadow · Gulliver's Travels",
      "Unit 7: P.T. Usha, the Golden Girl · Indian Cricket Team · Ranji's Wonderful Bat",
      "Unit 8: Half the Price · The Sheik's White Donkey",
    ]),
  ],
  Telugu: [
    L("AP · తెలుగు", ["అమ్మ ఒడి", "తృప్తి", "మాకొద్దీ తెల్ల దొరతనము", "సమయస్ఫూర్తి", "మన మహనీయులు (ఉపవాచకం)", "సుభాషితాలు",
      "మమకారం", "మేలుకొలుపు", "ధర్మ నిర్ణయం", "త్రిజట స్వప్నం", "డూడూ బసవన్న", "ఎంత మంచివారమ్మా….! (ఉపవాచకం)"]),
  ],
  Hindi: [
    L("TS · हिंदी", ["आम ले लो आम!", "हमारा गाँव", "रेलवे स्टेशन", "बाज़ार", "मेरा परिवार", "चिड़ियाघर", "मैदान", "बाल दिवस",
      "खुशियों की दुनिया", "चुक्की और जब्बार", "उद्यान", "बच्चे चले क्रिकेट खेलने"]),
  ],
});
Object.assign(A["Class 7"], {
  English: [
    L("AP · Honeycomb – Prose", ["Three Questions", "A Gift of Chappals", "Gopal and the Hilsa Fish",
      "The Ashes that Made Trees Bloom", "Quality", "Expert Detectives", "The Invention of Vita Wonk",
      "A Homage to our Brave Soldiers"]),
    L("AP · Honeycomb – Poems", ["The Squirrel", "The Rebel", "The Shed", "Chivvy", "Trees", "Mystery of the Talking Fan",
      "Dad and the Cat and the Tree · Garden Snake", "Meadow Surprises"]),
    L("AP · An Alien Hand", ["The Tiny Teacher", "Bringing up Kari", "Golu Grows a Nose", "Chandni", "The Bear Story",
      "A Tiger in the House", "An Alien Hand"]),
  ],
  Telugu: [
    L("AP · తెలుగు – సెమిస్టర్ 1", ["అక్షరం", "మాయాకంబళి", "చిన్ని శిశువు", "మర్రిచెట్టు", "పద్య పరిమళం", "మన విశిష్ట ఉత్సవాలు (ఉపవాచకం)"]),
    L("AP · తెలుగు – సెమిస్టర్ 2", ["కప్పతల్లి పెళ్ళి", "ఎద", "హితోక్తులు", "ప్రియ మిత్రునికి", "బాలచంద్రుని ప్రతిజ్ఞ", "స్ఫూర్తి ప్రదాతలు (ఉపవాచకం)"]),
  ],
  Hindi: [
    L("TS · हिंदी", ["मन करता है", "सच्चा दोस्त", "हिंदी दिवस", "अपना प्यारा भारत देश", "आसमान गिरा", "छुट्टी पत्र", "चारमीनार",
      "हमारे त्यौहार", "गुसाडी", "कबीर के दोहे", "साहसी सुनीता", "आत्मविश्वास"]),
  ],
});
Object.assign(A["Class 8"], {
  English: [
    L("AP · Honeydew – Prose", ["The Best Christmas Present in the World", "The Tsunami", "Glimpses of the Past",
      "Bepin Choudhury's Lapse of Memory", "The Summit Within", "This is Jody's Fawn", "A Visit to Cambridge",
      "A Short Monsoon Diary", "The Great Stone Face – I", "The Great Stone Face – II"]),
    L("AP · Honeydew – Poems", ["The Ant and the Cricket", "Geography Lesson", "Macavity: The Mystery Cat", "The Last Bargain",
      "The School Boy", "When I Set Out for Lyonnesse", "On the Grasshopper and Cricket"]),
    L("AP · It So Happened", ["How the Camel Got his Hump", "Children at Work", "The Selfish Giant", "The Treasure Within",
      "Princess September", "The Fight", "The Open Window", "Jalebis", "The Comet – I", "The Comet – II",
      "Ancient Education System of India"]),
    L("TS · English (units)", [
      "Unit 1 Family: The Tattered Blanket · My Mother · A Letter to a Friend",
      "Unit 2 Social Issues: Oliver Asks for More · The Cry of Children · Reaching the Unreached",
      "Unit 3 Humanity: The Selfish Giant (one-act play) · The Garden Within",
      "Unit 4 Science and Technology: The Fun They Had · Preteen Pretext · The Computer Game",
      "Unit 5 Education and Career: The Treasure Within · They Literally Build the Nation",
      "Unit 6 Art and Culture: The Story of Ikat · The Earthen Goblet · Maestro with a Mission",
      "Unit 7 Women Empowerment: Bonsai Life · I Can Take Care of Myself",
      "Unit 8 Gratitude: Dr. Dwarakanath Kotnis · Be Thankful · The Dead Rat",
    ]),
  ],
  Telugu: [
    L("AP · తెలుగు", ["ఆంధ్రవైభవం", "మాతృభూమి", "శతకసౌరభం", "నా యాత్ర", "సందేశం", "పయనం", "చైతన్యమూర్తులు (ఉపవాచకం)",
      "మేలిమలుపు", "చిరుమాలిన్యం", "నాటి చదువు", "సమదృష్టి", "భువనవిజయం", "ఆతిథ్యం", "కళా వారసత్వం (ఉపవాచకం)"]),
  ],
});

/** AP/TS subject key -> CBSE subject name (for AP's NCERT books in Classes 6–8). */
const NCERT_SUBJECT: Record<string, string> = {
  Mathematics: "Mathematics",
  "Physical Science": "Science",
  Biology: "Science",
  "Social Studies": "Social Science",
  // English: AP 6–8 uses Honeysuckle/Honeycomb/Honeydew (listed in A), not Poorvi.
  Hindi: "Hindi",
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
  if (m[subject]) return m[subject];
  // Inter subjects (Maths 1A…, Physics, Botany…) fold into the SSC groups for idea chips.
  const s = interSubjectKey(subject);
  if (/^Mathematics/.test(s)) return "Mathematics";
  if (s === "Physics" || s === "Chemistry") return "Physical Science";
  if (s === "Botany" || s === "Zoology") return "Biology";
  return s;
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
  if (interYear(className)) return interChapters(className, subject);
  const cls = classKey(className);
  const key = subjectKey(subject);
  const ts = A[cls]?.[key] ?? [];
  if (["Class 6", "Class 7", "Class 8"].includes(cls) && NCERT_SUBJECT[key]) {
    return [...apBooks(cls, NCERT_SUBJECT[key]), ...ts];
  }
  return ts;
}

/** Option value sent to Claude: "Chapter 3: Polynomials (బహుపదులు)". */
export function chapterValue(name: string, index: number, numbered: boolean): string {
  const [en, te] = name.split(" · ");
  return `${numbered ? `Chapter ${index + 1}: ` : ""}${en}${te ? ` (${te})` : ""}`;
}
