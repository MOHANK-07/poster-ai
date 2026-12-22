import Visit from "./components/visit";
import "@fontsource-variable/roboto";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata = { title: "Workspace · PosterAI" };

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <Visit>{children}</Visit>
      </body>
    </html>
  );
}
