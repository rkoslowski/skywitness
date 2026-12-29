import { type FormEvent, useState } from "react";
import * as api from "./api";

/** For someone who knows better than the images. A person reads it, and no result changes by itself. */
export function Report({ id }: { id: string }) {
  const [state, setState] = useState<"closed" | "open" | "sending" | "sent">("closed");
  const [text, setText] = useState("");
  const [problem, setProblem] = useState("");
  const send = (event: FormEvent) => {
    event.preventDefault();
    setState("sending");
    setProblem("");
    api.report(id, text).then(
      () => setState("sent"),
      (error: Error) => {
        setProblem(error.message);
        setState("open");
      },
    );
  };
  if (state === "sent")
    return (
      <p className="report" role="status">
        Thank you. A person will read it. The result stays as it is until then.
      </p>
    );
  if (state === "closed")
    return (
      <p className="report">
        <button type="button" className="plain" onClick={() => setState("open")}>
          This result is wrong
        </button>
      </p>
    );
  return (
    <form className="report" onSubmit={send}>
      <label htmlFor="wrong">What is wrong, and how do you know?</label>
      <textarea
        id="wrong"
        rows={4}
        maxLength={2000}
        required
        autoFocus
        value={text}
        aria-describedby="wrong-hint"
        onChange={(event) => setText(event.target.value)}
      />
      <p className="small" id="wrong-hint">
        A link to a source helps most. Please leave out names and contact details.
      </p>
      {problem && (
        <p className="problem" role="alert">
          {problem}
        </p>
      )}
      <p className="actions">
        <button type="submit" className="button" disabled={state === "sending" || !text.trim()}>
          Send the report
        </button>
        <button type="button" className="plain" onClick={() => setState("closed")}>
          Cancel
        </button>
      </p>
    </form>
  );
}
