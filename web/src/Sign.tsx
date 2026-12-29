import type { Outcome } from "./checks";

/** One shape for each verdict, so that nobody has to tell colours apart. */
const SHAPES: Record<Outcome, string> = {
  supported: "M6 12.5l4 4 8-9",
  contradicted: "M7 7l10 10M17 7L7 17",
  partly_checked: "M12 6v12M12 6a6 6 0 0 0 0 12",
  cannot_tell: "M9 9.5a3 3 0 1 1 4.2 2.7c-.9.4-1.2 1-1.2 2M12 17v.5",
  declined: "M7 12h10",
};

export function Sign({ outcome }: { outcome: Outcome }) {
  return (
    <svg className="sign" viewBox="0 0 24 24" aria-hidden="true">
      <circle cx="12" cy="12" r="10.5" />
      <path d={SHAPES[outcome]} />
    </svg>
  );
}
