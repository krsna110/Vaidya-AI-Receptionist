import ClinicScreen from "../ClinicScreen";
export const metadata = { title: "Staff desk · Vaidya" };
export default function Staff() {
  return <ClinicScreen template="admin.html" controller="admin.js" />;
}
