import "./globals.css";

export const metadata = {
  title: "Faceless Studio",
  description: "Faceless YouTube channel automation",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-gray-50">{children}</body>
    </html>
  );
}