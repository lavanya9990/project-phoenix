"use client";

import { FormEvent, KeyboardEvent, useEffect, useRef, useState } from "react";
import { BookOpen, ChevronRight, ExternalLink, Library, Plus, Send } from "lucide-react";
import { Citation, Health, ragApi, newSessionId, Step } from "@/lib/api";
import Answer from "./Answer";

type Message =
  | { id: number; role: "user"; text: string }
  | { id: number; role: "assistant"; text: string; citations: Citation[]; steps: Step[] }
  | { id: number; role: "error"; text: string };

// Omit "id" from each member of the union (plain Omit would merge them).
type WithoutId<T> = T extends unknown ? Omit<T, "id"> : never;
type NewMessage = WithoutId<Message>;

const EXAMPLES = [
  "What is the difference between WHERE and HAVING?",
  "How do I undo my last commit but keep my edits?",
  "How do I make my code wait until a fetch request finishes?",
];

const LABELS: Record<string, string> = {
  c: "C",
  cpp: "C++",
  css: "CSS",
  dsa: "DSA",
  html: "HTML",
  javascript: "JavaScript",
  nodejs: "Node.js",
  sql: "SQL",
  typescript: "TypeScript",
  cheatsheets: "Cheat sheets",
};

function label(subject: string): string {
  return LABELS[subject] ?? subject.replace(/-/g, " ").replace(/^\w/, (c) => c.toUpperCase());
}

function AssistantMessage({ message }: { message: Extract<Message, { role: "assistant" }> }) {
  const [active, setActive] = useState<number>();
  const cards = useRef<Record<number, HTMLAnchorElement | null>>({});
  const total = message.steps.reduce((sum, step) => sum + step.ms, 0);

  function cite(n: number) {
    setActive(n);
    cards.current[n]?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  return (
    <div className="bubble assistant">
      <Answer text={message.text} citationNumbers={message.citations.map((c) => c.n)} onCite={cite} />

      {message.citations.length > 0 && (
        <div className="sources">
          {message.citations.map((c) => (
            <a
              key={c.n}
              ref={(el) => {
                cards.current[c.n] = el;
              }}
              href={c.url}
              target="_blank"
              rel="noopener noreferrer"
              className={active === c.n ? "source active" : "source"}
            >
              <span className="num">{c.n}</span>
              <div>
                <strong>{c.title}</strong>
                <small>{c.heading}</small>
                <p>{c.snippet}</p>
                <em>
                  {c.url.replace(/^https?:\/\//, "")} <ExternalLink size={11} />
                </em>
              </div>
            </a>
          ))}
        </div>
      )}

      <details className="trace">
        <summary>
          <ChevronRight size={14} /> Agent steps ({message.steps.length}) · {Math.round(total)} ms
        </summary>
        <table>
          <tbody>
            {message.steps.map((step, i) => (
              <tr key={i}>
                <td className="node">{step.node}</td>
                <td>{step.detail}</td>
                <td className="ms">{step.ms.toFixed(0)} ms</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  );
}

export default function Home() {
  const [sessionId, setSessionId] = useState(newSessionId);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [subject, setSubject] = useState("");
  const [subjects, setSubjects] = useState<string[]>([]);
  const [health, setHealth] = useState<Health>();
  const [loading, setLoading] = useState(false);
  const nextId = useRef(1);
  const bottom = useRef<HTMLDivElement>(null);

  useEffect(() => {
    ragApi.subjects().then(setSubjects).catch(() => undefined);
    ragApi
      .health()
      .then(setHealth)
      .catch(() => setHealth(undefined));
  }, []);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  function push(message: NewMessage) {
    setMessages((current) => [...current, { ...message, id: nextId.current++ } as Message]);
  }

  async function send(text: string) {
    const question = text.trim();
    if (!question || loading) return;
    setInput("");
    push({ role: "user", text: question });
    setLoading(true);
    try {
      const result = await ragApi.chat(question, sessionId, subject);
      push({ role: "assistant", text: result.answer, citations: result.citations, steps: result.steps });
    } catch (e) {
      push({ role: "error", text: e instanceof Error ? e.message : "Could not reach the API." });
    } finally {
      setLoading(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void send(input);
  }

  function onKey(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void send(input);
    }
  }

  function newChat() {
    setSessionId(newSessionId());
    setMessages([]);
    setInput("");
  }

  return (
    <main>
      <header>
        <div className="brand">
          <span className="mark">
            <BookOpen size={19} />
          </span>
          <div>
            <strong>Phoenix Knowledge Assistant</strong>
            <small>Answers from Laviyx Learn lessons, with sources</small>
          </div>
        </div>
        <span className="status">
          <i className={health ? "ok" : "down"} />
          {health
            ? `${health.chunks.toLocaleString()} chunks · ${health.store} · ${health.llm_mode === "demo" ? "demo mode" : health.llm_model}`
            : "API offline"}
        </span>
      </header>

      <div className="toolbar">
        <label>
          <Library size={15} />
          <select value={subject} onChange={(e) => setSubject(e.target.value)} aria-label="Subject filter">
            <option value="">All subjects</option>
            {subjects.map((s) => (
              <option key={s} value={s}>
                {label(s)}
              </option>
            ))}
          </select>
        </label>
        <button className="ghost" onClick={newChat}>
          <Plus size={15} /> New chat
        </button>
      </div>

      <section className="thread">
        {messages.length === 0 && (
          <div className="welcome">
            <h1>Ask anything from the lessons</h1>
            <p>Answers are grounded in Laviyx Learn content and every claim links to its source lesson.</p>
            <div className="examples">
              {EXAMPLES.map((example) => (
                <button key={example} onClick={() => void send(example)}>
                  {example}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((message) =>
          message.role === "assistant" ? (
            <AssistantMessage key={message.id} message={message} />
          ) : (
            <div key={message.id} className={`bubble ${message.role}`}>
              {message.text}
            </div>
          ),
        )}

        {loading && (
          <div className="bubble assistant thinking">
            <span className="spinner" /> Rewriting, retrieving and checking sources…
          </div>
        )}
        <div ref={bottom} />
      </section>

      <form className="composer" onSubmit={submit}>
        <textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={onKey}
          placeholder={subject ? `Ask about ${label(subject)}…` : "Ask a question about programming…"}
          rows={2}
          maxLength={2000}
        />
        <button className="primary" disabled={loading || !input.trim()} aria-label="Send">
          <Send size={16} />
        </button>
      </form>
    </main>
  );
}
