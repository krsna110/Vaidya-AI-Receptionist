export const metadata = { title: "Research lab · Vaidya Clinic" };
export default function Layout({ children }) {
  return (
    <html lang="en">
      <head>
        <link rel="stylesheet" href="/static/clinic.css" />
      </head>
      <body>{children}</body>
    </html>
  );
}
