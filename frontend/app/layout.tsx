import type { Metadata } from "next";

import Header from "../components/Header";
import Footer from "../components/Footer";

import "./globals.css";


export const metadata: Metadata = {
  title: "AI GitHub Repository Assistant",
  description:
    "Analyze GitHub repositories using AI.",
};


export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {

  return (
    <html lang="en">

      <body>

        <Header />

        <main>
          {children}
        </main>

        <Footer />

      </body>

    </html>
  );
}