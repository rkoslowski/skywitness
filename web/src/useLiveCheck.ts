import { useCallback, useEffect, useRef, useState } from "react";
import * as api from "./api";
import type { Check } from "./checks";

const POLL_MS = 1000;

/** Where a new check is, from the empty form to the evidence. */
export type Live =
  | { phase: "form"; text: string; problem?: string }
  | { phase: "reading"; text: string }
  | { phase: "asking"; answer: api.Answer }
  | { phase: "running"; answer: api.Answer }
  | { phase: "drawing"; answer: api.Answer }
  | { phase: "interrupted"; answer: api.Answer; problem: string }
  | { phase: "done"; answer: api.Answer; check?: Check };

const why = (error: unknown) => (error instanceof Error ? error.message : String(error));

export function useLiveCheck() {
  const [live, setLive] = useState<Live>({ phase: "form", text: "" });
  const latest = useRef(0); // so that an old answer never replaces a newer one

  const follow = useCallback(async (run: number, answer: api.Answer): Promise<void> => {
    const stale = () => run !== latest.current;
    if (stale()) return;
    if (answer.status === "waiting") return setLive({ phase: "asking", answer });
    if (answer.status === "stopped")
      return setLive({ phase: "interrupted", answer, problem: "The check was interrupted." });
    if (answer.status === "running") {
      setLive({ phase: "running", answer });
      await new Promise((done) => setTimeout(done, POLL_MS));
      if (!stale()) return follow(run, await api.look(answer.id));
      return;
    }
    setLive({ phase: "drawing", answer });
    const check = await api.finished(answer);
    if (!stale()) setLive({ phase: "done", answer, check });
  }, []);

  const start = useCallback(
    async (text: string) => {
      const run = ++latest.current;
      setLive({ phase: "reading", text });
      try {
        const answer = await api.start(text);
        if (run === latest.current) history.replaceState(null, "", `#check=${answer.id}`);
        await follow(run, answer);
      } catch (error) {
        if (run === latest.current) setLive({ phase: "form", text, problem: why(error) });
      }
    },
    [follow],
  );

  /** Send something that runs until the verdict, and meanwhile look which step it is at. */
  const work = useCallback(
    async (answer: api.Answer, request: () => Promise<api.Answer>) => {
      const run = ++latest.current;
      setLive({ phase: "running", answer: { ...answer, step: undefined } });
      let working = true;
      const watch = async () => {
        while (working && run === latest.current) {
          await new Promise((done) => setTimeout(done, POLL_MS));
          const now = await api.look(answer.id).catch(() => null);
          if (working && run === latest.current && now?.status === "running")
            setLive({ phase: "running", answer: now });
        }
      };
      void watch();
      try {
        const result = await request();
        working = false;
        await follow(run, result);
      } catch (error) {
        working = false;
        if (run === latest.current) setLive({ phase: "interrupted", answer, problem: why(error) });
      }
    },
    [follow],
  );

  const confirm = useCallback(
    async (answer: api.Answer, given: api.Confirmation) => work(answer, () => api.confirm(answer.id, given)),
    [work],
  );
  const resume = useCallback(async (answer: api.Answer) => work(answer, () => api.resume(answer.id)), [work]);

  const open = useCallback(
    async (id: string) => {
      const run = ++latest.current;
      try {
        await follow(run, await api.look(id));
      } catch (error) {
        if (run === latest.current) setLive({ phase: "form", text: "", problem: why(error) });
      }
    },
    [follow],
  );

  const reset = useCallback((text = "") => {
    latest.current += 1;
    setLive({ phase: "form", text });
  }, []);

  useEffect(() => () => void (latest.current += 1), []);
  return { live, start, confirm, resume, open, reset };
}
