import { readFile } from "node:fs/promises";
import path from "node:path";
import Script from "next/script";

// Compile the maintained clinic templates at build time. The direct FastAPI
// entry uses these same files when Node is unavailable.
export default async function ClinicScreen({ template, controller }) {
  const root = path.resolve(process.cwd(), "../medical-receptionist/static");
  const source = await readFile(path.join(root, template), "utf8");
  const body = source.match(/<body[^>]*>([\s\S]*?)<\/body>/i);
  if (!body) throw new Error("Clinic template is missing its body");
  const markup = body[1].replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi, "");
  return (
    <>
      <div dangerouslySetInnerHTML={{ __html: markup }} />
      <Script src={"/static/" + controller} strategy="afterInteractive" />
      <Script
        id="clinic-navigation"
        strategy="afterInteractive"
      >{`const link=document.querySelector('.lab-link');if(link)link.hidden=false;`}</Script>
    </>
  );
}
