import "./globals.css";
import { Providers } from "./providers";

export const metadata = {
  title: "WicketWise",
  description: "Your personal AI IPL data assistant",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    // suppressHydrationWarning is required by next-themes, which sets the theme class on <html>
    // from an inline script before React hydrates (fe-4).
    <html lang="en" suppressHydrationWarning>
      <body className="antialiased">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
