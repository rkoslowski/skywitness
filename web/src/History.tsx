import { useEffect, useState } from "react";
import * as api from "./api";
import { longDay, OUTCOMES } from "./checks";
import { Sign } from "./Sign";

const AT_ONCE = 50;

const OPEN: Record<Exclude<api.Past["status"], "done">, string> = {
  waiting: "Waiting for your answer",
  running: "Still running",
  stopped: "Interrupted",
};

/** Every check that this server has saved, newest first. */
export function History() {
  const [past, setPast] = useState<api.Past[] | null>(null);
  const [limit, setLimit] = useState(AT_ONCE);
  const [problem, setProblem] = useState("");

  useEffect(() => {
    api.past(limit).then(setPast, (error: Error) => setProblem(error.message));
  }, [limit]);

  return (
    <div className="history">
      <header>
        <h1>Skywitness</h1>
        <nav className="ways">
          <a href="./">Check a new claim</a>
        </nav>
      </header>
      <main>
        <h2>Past checks</h2>
        {problem && (
          <p className="problem" role="alert">
            {problem}
          </p>
        )}
        {past?.length === 0 && <p>Nothing was checked here yet.</p>}
        <ul className="past">
          {past?.map((check) => (
            <li key={check.id}>
              <a href={api.page(check.id)}>
                {check.picture ? <img src={`checks/${check.id}/map/small.webp`} alt="" loading="lazy" /> : <i />}
                <span>
                  <strong>{check.text}</strong>
                  <small>
                    {check.outcome ? (
                      <>
                        <Sign outcome={check.outcome} /> {OUTCOMES[check.outcome]}
                      </>
                    ) : (
                      check.status !== "done" && OPEN[check.status]
                    )}
                    , {longDay(check.begun.slice(0, 10))}
                  </small>
                </span>
              </a>
            </li>
          ))}
        </ul>
        {past?.length === limit && (
          <button type="button" className="button" onClick={() => setLimit(limit + AT_ONCE)}>
            Show older checks
          </button>
        )}
      </main>
    </div>
  );
}
