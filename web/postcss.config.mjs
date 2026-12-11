import tailwindcss from "@tailwindcss/postcss";
import postcssImport from "postcss-import";

const config = {
  plugins: [postcssImport(), tailwindcss()],
};

export default config;