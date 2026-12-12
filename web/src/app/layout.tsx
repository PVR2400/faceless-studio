import "./globals.css";
import Shell from "../components/Shell";

export const metadata = {
  title: "Faceless Studio",
  description: "Faceless YouTube channel automation — topic to published video",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>
        <Shell>{children}</Shell>
      </body>
    </html>
  );
}
