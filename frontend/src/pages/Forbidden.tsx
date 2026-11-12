import { Link } from "react-router-dom";
import { Button, Empty } from "@/components/ui";

/** 403 message page (Table 14): role or house not allowed. */
export default function ForbiddenPage({ notFound }: { notFound?: boolean }) {
  return (
    <Empty title={notFound ? "This page does not exist" : "You may not open this page"} action={<Button asChild><Link to="/">Go to your home page</Link></Button>}>
      {notFound ? "Check the address, or use the menu." : "This home or page is not part of your account. The attempt was recorded."}
    </Empty>
  );
}

export function ErrorState({ error }: { error: unknown }) {
  const e = error as { status?: number; message?: string };
  if (e?.status === 403 || e?.status === 404) return <ForbiddenPage notFound={e.status === 404} />;
  return <Empty title="We could not load this page">{e?.message ?? "Try again in a moment."}</Empty>;
}
