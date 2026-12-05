import ClinicScreen from "../ClinicScreen";
export const metadata = { title: "Patient reception · Vaidya" };
export default function Reception() {
  return <ClinicScreen template="chat.html" controller="patient.js" />;
}
