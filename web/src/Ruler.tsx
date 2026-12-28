import type { Check } from "./checks";

/** The claimed and the measured size on one scale, like the scale bar of a map. */
export function Ruler({ check }: { check: Check }) {
  const { unit, best, low, high } = check.size;
  const claimed = check.claim.claimed ?? (check.claim.dried_up ? 100 : null);
  const end = unit === "percent" ? 100 : Math.max(claimed ?? 0, high) * 1.04;
  const at = (value: number) => `${(100 * Math.min(value, end)) / end}%`;
  return (
    <dl className="ruler">
      {claimed !== null && (
        <div>
          <dt>Claimed</dt>
          <dd>{check.card.claimed ?? "dried up"}</dd>
          <div className="ruler-track" aria-hidden="true">
            <span className="ruler-claimed" style={{ width: at(claimed) }} />
          </div>
        </div>
      )}
      <div>
        <dt>Measured</dt>
        <dd>{check.card.measured}</dd>
        <div className="ruler-track" aria-hidden="true">
          <span className="ruler-measured" style={{ width: at(best) }} />
          <span className="ruler-range" style={{ left: at(low), right: `calc(100% - ${at(high)})` }} />
        </div>
        <p>
          Likely between {check.card.range[0]} and {check.card.range[1]}
        </p>
      </div>
    </dl>
  );
}
