// CBSE chapter lists (NCERT textbooks, rationalised syllabus) for the lesson
// chapter picker. Classes / subjects without a list fall back to free text.

// numbered: show "1. …" and send "Chapter N: …" even inside a book group.
export type ChapterGroup = { book?: string; numbered?: boolean; chapters: string[] };

export const CBSE_CLASSES = ["Class 6", "Class 7", "Class 8", "Class 9", "Class 10"] as const;
export const CBSE_SUBJECTS = ["Mathematics", "Science", "Social Science", "English", "Hindi"] as const;

const C: Record<string, Record<string, ChapterGroup[]>> = {
  "Class 10": {
    Mathematics: [
      {
        chapters: [
          "Real Numbers",
          "Polynomials",
          "Pair of Linear Equations in Two Variables",
          "Quadratic Equations",
          "Arithmetic Progressions",
          "Triangles",
          "Coordinate Geometry",
          "Introduction to Trigonometry",
          "Some Applications of Trigonometry",
          "Circles",
          "Areas Related to Circles",
          "Surface Areas and Volumes",
          "Statistics",
          "Probability",
        ],
      },
    ],
    Science: [
      {
        chapters: [
          "Chemical Reactions and Equations",
          "Acids, Bases and Salts",
          "Metals and Non-metals",
          "Carbon and its Compounds",
          "Life Processes",
          "Control and Coordination",
          "How do Organisms Reproduce?",
          "Heredity",
          "Light – Reflection and Refraction",
          "The Human Eye and the Colourful World",
          "Electricity",
          "Magnetic Effects of Electric Current",
          "Our Environment",
        ],
      },
    ],
    "Social Science": [
      {
        book: "History – India and the Contemporary World II",
        chapters: [
          "The Rise of Nationalism in Europe",
          "Nationalism in India",
          "The Making of a Global World",
          "The Age of Industrialisation",
          "Print Culture and the Modern World",
        ],
      },
      {
        book: "Geography – Contemporary India II",
        chapters: [
          "Resources and Development",
          "Forest and Wildlife Resources",
          "Water Resources",
          "Agriculture",
          "Minerals and Energy Resources",
          "Manufacturing Industries",
          "Lifelines of National Economy",
        ],
      },
      {
        book: "Political Science – Democratic Politics II",
        chapters: [
          "Power Sharing",
          "Federalism",
          "Gender, Religion and Caste",
          "Political Parties",
          "Outcomes of Democracy",
        ],
      },
      {
        book: "Economics – Understanding Economic Development",
        chapters: [
          "Development",
          "Sectors of the Indian Economy",
          "Money and Credit",
          "Globalisation and the Indian Economy",
          "Consumer Rights",
        ],
      },
    ],
    English: [
      {
        book: "First Flight – Prose",
        chapters: [
          "A Letter to God",
          "Nelson Mandela: Long Walk to Freedom",
          "Two Stories about Flying",
          "From the Diary of Anne Frank",
          "Glimpses of India",
          "Mijbil the Otter",
          "Madam Rides the Bus",
          "The Sermon at Benares",
          "The Proposal",
        ],
      },
      {
        book: "First Flight – Poems",
        chapters: [
          "Dust of Snow",
          "Fire and Ice",
          "A Tiger in the Zoo",
          "How to Tell Wild Animals",
          "The Ball Poem",
          "Amanda!",
          "The Trees",
          "Fog",
          "The Tale of Custard the Dragon",
          "For Anne Gregory",
        ],
      },
      {
        book: "Footprints without Feet",
        chapters: [
          "A Triumph of Surgery",
          "The Thief's Story",
          "The Midnight Visitor",
          "A Question of Trust",
          "Footprints without Feet",
          "The Making of a Scientist",
          "The Necklace",
          "Bholi",
          "The Book That Saved the Earth",
        ],
      },
    ],
  },
  "Class 9": {
    Mathematics: [
      {
        chapters: [
          "Number Systems",
          "Polynomials",
          "Coordinate Geometry",
          "Linear Equations in Two Variables",
          "Introduction to Euclid's Geometry",
          "Lines and Angles",
          "Triangles",
          "Quadrilaterals",
          "Circles",
          "Heron's Formula",
          "Surface Areas and Volumes",
          "Statistics",
        ],
      },
    ],
    Science: [
      {
        chapters: [
          "Matter in Our Surroundings",
          "Is Matter Around Us Pure?",
          "Atoms and Molecules",
          "Structure of the Atom",
          "The Fundamental Unit of Life",
          "Tissues",
          "Motion",
          "Force and Laws of Motion",
          "Gravitation",
          "Work and Energy",
          "Sound",
          "Improvement in Food Resources",
        ],
      },
    ],
    "Social Science": [
      {
        book: "History – India and the Contemporary World I",
        chapters: [
          "The French Revolution",
          "Socialism in Europe and the Russian Revolution",
          "Nazism and the Rise of Hitler",
          "Forest Society and Colonialism",
          "Pastoralists in the Modern World",
        ],
      },
      {
        book: "Geography – Contemporary India I",
        chapters: [
          "India – Size and Location",
          "Physical Features of India",
          "Drainage",
          "Climate",
          "Natural Vegetation and Wildlife",
          "Population",
        ],
      },
      {
        book: "Political Science – Democratic Politics I",
        chapters: [
          "What is Democracy? Why Democracy?",
          "Constitutional Design",
          "Electoral Politics",
          "Working of Institutions",
          "Democratic Rights",
        ],
      },
      {
        book: "Economics",
        chapters: [
          "The Story of Village Palampur",
          "People as Resource",
          "Poverty as a Challenge",
          "Food Security in India",
        ],
      },
    ],
    English: [
      {
        book: "Beehive – Prose",
        chapters: [
          "The Fun They Had",
          "The Sound of Music",
          "The Little Girl",
          "A Truly Beautiful Mind",
          "The Snake and the Mirror",
          "My Childhood",
          "Reach for the Top",
          "Kathmandu",
          "If I Were You",
        ],
      },
      {
        book: "Beehive – Poems",
        chapters: [
          "The Road Not Taken",
          "Wind",
          "Rain on the Roof",
          "The Lake Isle of Innisfree",
          "A Legend of the Northland",
          "No Men Are Foreign",
          "On Killing a Tree",
          "A Slumber Did My Spirit Seal",
        ],
      },
      {
        book: "Moments",
        chapters: [
          "The Lost Child",
          "The Adventures of Toto",
          "Iswaran the Storyteller",
          "In the Kingdom of Fools",
          "The Happy Prince",
          "Weathering the Storm in Ersama",
          "The Last Leaf",
          "A House Is Not a Home",
          "The Beggar",
        ],
      },
    ],
  },
};

// Class 10 Hindi (rationalised NCERT books) — typed from memory, please review.
C["Class 10"].Hindi = [
  {
    book: "Course A · क्षितिज (Kshitij) 2",
    chapters: [
      "सूरदास — पद",
      "तुलसीदास — राम-लक्ष्मण-परशुराम संवाद",
      "जयशंकर प्रसाद — आत्मकथ्य",
      "सूर्यकांत त्रिपाठी 'निराला' — उत्साह, अट नहीं रही है",
      "नागार्जुन — यह दंतुरित मुसकान, फसल",
      "मंगलेश डबराल — संगतकार",
      "स्वयं प्रकाश — नेताजी का चश्मा",
      "रामवृक्ष बेनीपुरी — बालगोबिन भगत",
      "यशपाल — लखनवी अंदाज़",
      "मन्नू भंडारी — एक कहानी यह भी",
      "यतींद्र मिश्र — नौबतखाने में इबादत",
      "भदंत आनंद कौसल्यायन — संस्कृति",
    ],
  },
  { book: "Course A · कृतिका (Kritika) 2", chapters: ["माता का अँचल", "साना-साना हाथ जोड़ि", "मैं क्यों लिखता हूँ?"] },
  {
    book: "Course B · स्पर्श (Sparsh) 2",
    chapters: [
      "कबीर — साखी",
      "मीरा — पद",
      "मैथिलीशरण गुप्त — मनुष्यता",
      "सुमित्रानंदन पंत — पर्वत प्रदेश में पावस",
      "कैफ़ी आज़मी — कर चले हम फ़िदा",
      "रवींद्रनाथ ठाकुर — आत्मत्राण",
      "प्रेमचंद — बड़े भाई साहब",
      "सीताराम सेकसरिया — डायरी का एक पन्ना",
      "लीलाधर मंडलोई — तताँरा-वामीरो कथा",
      "प्रहलाद अग्रवाल — तीसरी कसम के शिल्पकार शैलेंद्र",
      "निदा फ़ाज़ली — अब कहाँ दूसरे के दुख से दुखी होने वाले",
      "रवींद्र केलेकर — पतझर में टूटी पत्तियाँ",
      "हबीब तनवीर — कारतूस",
    ],
  },
  { book: "Course B · संचयन (Sanchayan) 2", chapters: ["हरिहर काका", "सपनों के-से दिन", "टोपी शुक्ला"] },
];

// Class 9 Hindi (rationalised NCERT books) — typed from memory, please review.
C["Class 9"] = C["Class 9"] ?? {};
C["Class 9"].Hindi = [
  {
    book: "Course A · क्षितिज (Kshitij) 1",
    chapters: [
      "प्रेमचंद — दो बैलों की कथा",
      "राहुल सांकृत्यायन — ल्हासा की ओर",
      "श्यामाचरण दुबे — उपभोक्तावाद की संस्कृति",
      "जाबिर हुसैन — साँवले सपनों की याद",
      "हरिशंकर परसाई — प्रेमचंद के फटे जूते",
      "महादेवी वर्मा — मेरे बचपन के दिन",
      "कबीर — साखियाँ एवं सबद",
      "ललद्यद — वाख",
      "रसखान — सवैये",
      "माखनलाल चतुर्वेदी — कैदी और कोकिला",
      "सुमित्रानंदन पंत — ग्राम श्री",
      "सर्वेश्वर दयाल सक्सेना — मेघ आए",
      "राजेश जोशी — बच्चे काम पर जा रहे हैं",
    ],
  },
  { book: "Course A · कृतिका (Kritika) 1", chapters: ["इस जल प्रलय में", "मेरे संग की औरतें", "रीढ़ की हड्डी"] },
  {
    book: "Course B · स्पर्श (Sparsh) 1",
    chapters: [
      "यशपाल — दुःख का अधिकार",
      "बचेंद्री पाल — एवरेस्ट: मेरी शिखर यात्रा",
      "शरद जोशी — तुम कब जाओगे, अतिथि",
      "धीरंजन मालवे — वैज्ञानिक चेतना के वाहक: चंद्रशेखर वेंकट रामन",
      "रैदास — पद",
      "रहीम — दोहे",
      "रामधारी सिंह 'दिनकर' — गीत-अगीत",
    ],
  },
  {
    book: "Course B · संचयन (Sanchayan) 1",
    chapters: ["महादेवी वर्मा — गिल्लू", "श्रीराम शर्मा — स्मृति", "के. विक्रम सिंह — कल्लू कुम्हार की उनाकोटी", "धर्मवीर भारती — मेरा छोटा-सा निजी पुस्तकालय"],
  },
];

// Classes 6–8: the new NCERT books (NCF 2023). Class 6 typed from memory;
// Classes 7–8 checked against public chapter indexes (Dec 2026). Part 2 books
// are listed where they exist.
C["Class 6"] = {
  Mathematics: [
    {
      book: "Ganita Prakash",
      numbered: true,
      chapters: [
        "Patterns in Mathematics",
        "Lines and Angles",
        "Number Play",
        "Data Handling and Presentation",
        "Prime Time",
        "Perimeter and Area",
        "Fractions",
        "Playing with Constructions",
        "Symmetry",
        "The Other Side of Zero",
      ],
    },
  ],
  Science: [
    {
      book: "Curiosity",
      numbered: true,
      chapters: [
        "The Wonderful World of Science",
        "Diversity in the Living World",
        "Mindful Eating: A Path to a Healthy Body",
        "Exploring Magnets",
        "Measurement of Length and Motion",
        "Materials Around Us",
        "Temperature and its Measurement",
        "A Journey through States of Water",
        "Methods of Separation in Everyday Life",
        "Living Creatures: Exploring their Characteristics",
        "Nature's Treasures",
        "Beyond Earth",
      ],
    },
  ],
  "Social Science": [
    {
      book: "Exploring Society: India and Beyond",
      numbered: true,
      chapters: [
        "Locating Places on the Earth",
        "Oceans and Continents",
        "Landforms and Life",
        "Timeline and Sources of History",
        "India, That Is Bharat",
        "The Beginnings of Indian Civilisation",
        "India's Cultural Roots",
        "Unity in Diversity, or 'Many in the One'",
        "Family and Community",
        "Grassroots Democracy – Part 1: Governance",
        "Grassroots Democracy – Part 2: Local Government in Rural Areas",
        "Grassroots Democracy – Part 3: Local Government in Urban Areas",
        "The Value of Work",
        "Economic Activities Around Us",
      ],
    },
  ],
  English: [
    {
      book: "Poorvi",
      chapters: [
        "Unit 1: Fables and Folk Tales",
        "Unit 2: Friendship",
        "Unit 3: Nurturing Nature",
        "Unit 4: Sports and Wellness",
        "Unit 5: Culture and Tradition",
      ],
    },
  ],
  Hindi: [
    {
      book: "मल्हार (Malhar)",
      numbered: true,
      chapters: [
        "मातृभूमि",
        "गोल",
        "पहली बूँद",
        "हार की जीत",
        "रहीम के दोहे",
        "मेरी माँ",
        "जलाते चलो",
        "सत्रिया और बिहू नृत्य",
        "मैया मैं नहिं माखन खायो",
        "परीक्षा",
        "चेतक की वीरता",
        "हिंद महासागर में छोटा-सा हिंदुस्तान",
        "पेड़ की बात",
      ],
    },
  ],
};

C["Class 7"] = {
  Mathematics: [
    {
      book: "Ganita Prakash – Part 1",
      numbered: true,
      chapters: [
        "Large Numbers Around Us",
        "Arithmetic Expressions",
        "A Peek Beyond the Point",
        "Expressions using Letter-Numbers",
        "Parallel and Intersecting Lines",
        "Number Play",
        "A Tale of Three Intersecting Lines",
        "Working with Fractions",
      ],
    },
    {
      book: "Ganita Prakash – Part 2",
      numbered: true,
      chapters: [
        "Geometric Twins",
        "Operations with Integers",
        "Finding Common Ground",
        "Another Peek Beyond the Point",
        "Connecting the Dots…",
        "Constructions and Tilings",
        "Finding the Unknown",
      ],
    },
  ],
  Science: [
    {
      book: "Curiosity",
      numbered: true,
      chapters: [
        "The Ever-Evolving World of Science",
        "Exploring Substances: Acidic, Basic, and Neutral",
        "Electricity: Circuits and their Components",
        "The World of Metals and Non-metals",
        "Changes Around Us: Physical and Chemical",
        "Adolescence: A Stage of Growth and Change",
        "Heat Transfer in Nature",
        "Measurement of Time and Motion",
        "Life Processes in Animals",
        "Life Processes in Plants",
        "Light: Shadows and Reflections",
        "Earth, Moon, and the Sun",
      ],
    },
  ],
  "Social Science": [
    {
      book: "Exploring Society – Part 1",
      numbered: true,
      chapters: [
        "Geographical Diversity of India",
        "Understanding the Weather",
        "Climates of India",
        "New Beginnings: Cities and States",
        "The Rise of Empires",
        "The Age of Reorganisation",
        "The Gupta Era: An Age of Tireless Creativity",
        "How the Land Becomes Sacred",
        "From the Rulers to the Ruled: Types of Governments",
        "The Constitution of India — An Introduction",
        "From Barter to Money",
        "Understanding Markets",
      ],
    },
    {
      book: "Exploring Society – Part 2",
      numbered: true,
      chapters: [
        "The Story of Indian Farming",
        "India and Her Neighbours",
        "Empires and Kingdoms: 6th to 10th Centuries",
        "Turning Tides: 11th and 12th Centuries",
        "India, a Home to Many",
        "The State, the Government, and You",
        "Infrastructure: Engine of India's Development",
        "Banks and the Magic of Finance",
      ],
    },
  ],
  English: [
    {
      book: "Poorvi",
      chapters: [
        "Unit 1: Learning Together",
        "Unit 2: Wit and Humour",
        "Unit 3: Dreams and Discoveries",
        "Unit 4: Travel and Adventure",
        "Unit 5: Bravehearts",
      ],
    },
  ],
  Hindi: [
    {
      book: "मल्हार (Malhar)",
      numbered: true,
      chapters: [
        "माँ, कह एक कहानी",
        "तीन बुद्धिमान",
        "फूल और काँटा",
        "पानी रे पानी",
        "नहीं होना बीमार",
        "गिरिधर कविराय की कुंडलियाँ",
        "वर्षा-बहार",
        "बिरजू महाराज से साक्षात्कार",
        "चिड़िया",
        "मीरा के पद",
      ],
    },
  ],
};

C["Class 8"] = {
  Mathematics: [
    {
      book: "Ganita Prakash – Part 1",
      numbered: true,
      chapters: [
        "A Square and A Cube",
        "Power Play",
        "A Story of Numbers",
        "Quadrilaterals",
        "Number Play",
        "We Distribute, Yet Things Multiply",
        "Proportional Reasoning – 1",
      ],
    },
    {
      book: "Ganita Prakash – Part 2",
      numbered: true,
      chapters: [
        "Fractions in Disguise",
        "The Baudhayana-Pythagoras Theorem",
        "Proportional Reasoning – 2",
        "Exploring Some Geometric Themes",
        "Tales by Dots and Lines",
        "Algebra Play",
        "Area",
      ],
    },
  ],
  Science: [
    {
      book: "Curiosity",
      numbered: true,
      chapters: [
        "Exploring the Investigative World of Science",
        "The Invisible Living World: Beyond Our Naked Eye",
        "Health: The Ultimate Treasure",
        "Electricity: Magnetic and Heating Effects",
        "Exploring Forces",
        "Pressure, Winds, Storms, and Cyclones",
        "Particulate Nature of Matter",
        "Nature of Matter: Elements, Compounds, and Mixtures",
        "The Amazing World of Solutes, Solvents, and Solutions",
        "Light: Mirrors and Lenses",
        "Keeping Time with the Skies",
        "How Nature Works in Harmony",
        "Our Home: Earth, a Unique Life Sustaining Planet",
      ],
    },
  ],
  "Social Science": [
    {
      book: "Exploring Society – Part 1",
      numbered: true,
      chapters: [
        "Natural Resources and Their Use",
        "Reshaping India's Political Map",
        "The Rise of the Marathas",
        "The Colonial Era in India",
        "Universal Franchise and India's Electoral System",
        "The Parliamentary System: Legislature and Executive",
        "Factors of Production",
      ],
    },
  ],
  English: [
    {
      book: "Poorvi",
      chapters: [
        "Unit 1: Wit and Wisdom",
        "Unit 2: Values and Dispositions",
        "Unit 3: Mystery and Magic",
        "Unit 4: Environment",
        "Unit 5: Science and Curiosity",
      ],
    },
  ],
  Hindi: [
    {
      book: "मल्हार (Malhar)",
      numbered: true,
      chapters: [
        "स्वदेश",
        "दो गौरैया",
        "एक आशीर्वाद",
        "हरिद्वार",
        "कबीर के दोहे",
        "एक टोकरी भर मिट्टी",
        "मत बाँधो",
        "नए मेहमान",
        "आदमी का अनुपात",
        "तरुण के स्वप्न",
      ],
    },
  ],
};

/** Chapter groups for a CBSE class + subject, or [] when we have no list. */
export function cbseChapters(className: string, subject: string): ChapterGroup[] {
  return C[className]?.[subject] ?? [];
}
