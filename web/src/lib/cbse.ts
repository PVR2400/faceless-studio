// CBSE chapter lists (NCERT textbooks, rationalised syllabus) for the lesson
// chapter picker. Classes / subjects without a list fall back to free text.

export type ChapterGroup = { book?: string; chapters: string[] };

export const CBSE_CLASSES = ["Class 6", "Class 7", "Class 8", "Class 9", "Class 10"] as const;
export const CBSE_SUBJECTS = ["Mathematics", "Science", "Social Science", "English"] as const;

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

/** Chapter groups for a CBSE class + subject, or [] when we have no list. */
export function cbseChapters(className: string, subject: string): ChapterGroup[] {
  return C[className]?.[subject] ?? [];
}
