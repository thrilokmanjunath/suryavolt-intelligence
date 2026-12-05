import { Link } from "react-router";
import { EmptyState } from "@/components/ui";

export default function NotFound() {
  return (
    <EmptyState title="This page does not exist" body="The link may be out of date. Pick a workspace from the menu, or go back to the overview."
      action={<Link className="text-sm font-medium text-accent-ink underline" to="/">Go to the overview</Link>} />
  );
}
