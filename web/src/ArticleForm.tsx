import { type FormEvent, useState } from "react";
import * as api from "./api";
import { longDay } from "./checks";

interface Props {
  /** The article stays open, so that its next claim can be checked too. */
  article: api.Article | null;
  busy: boolean;
  onRead: (article: api.Article | null) => void;
  onPick: (claim: { sentence: string; claim: string }) => void;
}

/** A link to an article, and the sentences in it that can be checked. */
export function ArticleForm({ article, busy, onRead, onPick }: Props) {
  const [url, setUrl] = useState("");
  const [reading, setReading] = useState(false);
  const [problem, setProblem] = useState("");
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setReading(true);
    setProblem("");
    onRead(null);
    try {
      onRead(await api.article(url.trim()));
    } catch (error) {
      setProblem(error instanceof Error ? error.message : String(error));
    } finally {
      setReading(false);
    }
  };
  return (
    <section className="article">
      <form className="search" onSubmit={submit}>
        <label htmlFor="article">Or find claims in an article</label>
        <input
          id="article"
          type="url"
          required
          maxLength={2000}
          placeholder="https://"
          value={url}
          readOnly={reading}
          onChange={(event) => setUrl(event.target.value)}
        />
        <button type="submit" disabled={reading || busy}>
          {reading ? "Reading" : "Read"}
        </button>
      </form>
      <div role="status">
        {problem && <p className="problem">{problem}</p>}
        {article && (
          <>
            <h2>{article.title || "This article"}</h2>
            <p className="small">
              {article.published && `Published on ${longDay(article.published)}. `}
              {article.claims.length > 0
                ? "Pick a sentence to check. Each one stands as in the article."
                : "No sentence was found that says how a fire, a lake or a forest changed. Only articles in English work. You can also paste a sentence above."}
            </p>
            <ul className="examples">
              {article.claims.map((found) => (
                <li key={found.sentence}>
                  <button type="button" disabled={busy} onClick={() => onPick(found)}>
                    {found.sentence}
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    </section>
  );
}
