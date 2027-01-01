import { redirect } from "next/navigation";

/** No website here, only the product. /home sends people who are not logged in to /auth. */
export default function Page() {
  redirect("/home");
}
