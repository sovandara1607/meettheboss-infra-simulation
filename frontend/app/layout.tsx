import "./style.css";
export const metadata = {
  title: "MeetTheBoss · Workspace lab",
  description: "Local capstone simulation",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
