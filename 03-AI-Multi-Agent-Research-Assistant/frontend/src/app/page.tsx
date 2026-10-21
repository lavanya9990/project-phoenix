"use client";

import { useCallback, useEffect, useState } from "react";
import {
  BookOpen,
  Check,
  Clipboard,
  Download,
  ExternalLink,
  FileText,
  Search,
  Trash2,
} from "lucide-react";
import { Depth, Research, researchApi } from "@/lib/api";
import { exportResearchPdf } from "@/lib/pdf";

const STEPS = ["Plan", "Research", "Analyze", "Fact-check", "Write"];
const DEPTHS: Depth[] = ["quick", "standard", "deep"];

function hostname(url: string): string {
  try {
    return new URL(url).hostname;
  } catch {
    return url;
  }
}

export default function Home() {
  const [topic, setTopic] = useState("");
  const [depth, setDepth] = useState<Depth>("standard");
  const [history, setHistory] = useState<Research[]>([]);
  const [selected, setSelected] = useState<Research>();
  const [loading, setLoading] = useState(false);
  const [pdfLoading, setPdfLoading] = useState(false);
  const [error, setError] = useState("");

  const refresh = useCallback(
    () =>
      researchApi
        .list()
        .then(setHistory)
        .catch(() => setError("Could not connect to the research API.")),
    [],
  );

  useEffect(() => {
    void refresh();
  }, [refresh]);

  async function start() {
    setLoading(true);
    setError("");
    try {
      const result = await researchApi.create(topic.trim(), depth);
      setSelected(result);
      await refresh();
      if (result.status === "failed") {
        setError(result.error_message || "Research failed.");
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Research failed.");
    } finally {
      setLoading(false);
    }
  }

  async function remove(id: number) {
    try {
      await researchApi.remove(id);
      if (selected?.research_id === id) setSelected(undefined);
      await refresh();
    } catch {
      setError("Could not delete this research result.");
    }
  }

  function downloadMarkdown() {
    if (!selected) return;
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([selected.final_report], { type: "text/markdown" }));
    link.download = `phoenix-research-${selected.research_id}.md`;
    link.click();
    URL.revokeObjectURL(link.href);
  }

  async function downloadPdf() {
    if (!selected) return;
    setPdfLoading(true);
    setError("");
    try {
      await exportResearchPdf(selected);
    } catch {
      setError("PDF generation failed. Please try again or use the Markdown download.");
    } finally {
      setPdfLoading(false);
    }
  }

  return (
    <main>
      <header>
        <div className="brand">
          <span className="mark">
            <Search size={19} />
          </span>
          <div>
            <strong>Phoenix Research</strong>
            <small>Multi-agent intelligence workspace</small>
          </div>
        </div>
        <span className="status">
          <i /> API workspace
        </span>
      </header>

      <div className="shell">
        <aside>
          <div className="asideTitle">
            <span>Research history</span>
            <span>{history.length}</span>
          </div>
          <div className="history">
            {history.map((item) => (
              <div
                key={item.research_id}
                className={`historyItem ${selected?.research_id === item.research_id ? "active" : ""}`}
              >
                <button onClick={() => setSelected(item)}>
                  <strong>{item.topic}</strong>
                  <small>
                    {new Date(item.created_at).toLocaleDateString()} · {item.research_depth}
                  </small>
                </button>
                <button
                  className="icon"
                  title="Delete research"
                  aria-label="Delete research"
                  onClick={() => remove(item.research_id)}
                >
                  <Trash2 size={15} />
                </button>
              </div>
            ))}
            {!history.length && <p className="empty">Completed research will appear here.</p>}
          </div>
        </aside>

        <section className="workspace">
          <div className="composer">
            <label htmlFor="topic">What would you like to investigate?</label>
            <textarea
              id="topic"
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              placeholder="e.g. AI automation opportunities for dental clinics"
            />
            <div className="controls">
              <div className="segments" aria-label="Research depth">
                {DEPTHS.map((option) => (
                  <button
                    key={option}
                    className={depth === option ? "chosen" : ""}
                    onClick={() => setDepth(option)}
                  >
                    {option}
                  </button>
                ))}
              </div>
              <button
                className="primary"
                disabled={loading || topic.trim().length < 3}
                onClick={start}
              >
                <Search size={17} />
                {loading ? "Researching..." : "Start research"}
              </button>
            </div>
          </div>

          {error && <div className="error">{error}</div>}

          {loading && (
            <div className="progress">
              {STEPS.map((step, index) => (
                <div key={step}>
                  <span>{index === 0 ? <span className="spinner" /> : index + 1}</span>
                  <small>{step}</small>
                </div>
              ))}
            </div>
          )}

          {selected && (
            <div className="results">
              <div className="resultHead">
                <div>
                  <span className={`badge ${selected.status}`}>{selected.status}</span>
                  <h1>{selected.topic}</h1>
                </div>
                {selected.final_report && (
                  <div className="actions">
                    <button
                      title="Copy report"
                      aria-label="Copy report"
                      onClick={() => navigator.clipboard.writeText(selected.final_report)}
                    >
                      <Clipboard size={17} />
                    </button>
                    <button title="Download Markdown" aria-label="Download Markdown" onClick={downloadMarkdown}>
                      <Download size={17} />
                    </button>
                    <button
                      title="Download PDF"
                      aria-label="Download PDF"
                      disabled={pdfLoading}
                      onClick={downloadPdf}
                    >
                      <FileText size={17} />
                      <span>PDF</span>
                    </button>
                  </div>
                )}
              </div>

              {selected.plan.length > 0 && (
                <section className="block">
                  <h2>
                    <BookOpen size={18} /> Research plan
                  </h2>
                  <ol>
                    {selected.plan.map((item, index) => (
                      <li key={index}>
                        <span>{index + 1}</span>
                        <div>
                          <strong>{item.question}</strong>
                          <p>{item.rationale}</p>
                        </div>
                      </li>
                    ))}
                  </ol>
                </section>
              )}

              {selected.final_report && (
                <section className="block report">
                  <h2>
                    <Check size={18} /> Final report
                  </h2>
                  <pre>{selected.final_report}</pre>
                </section>
              )}

              {selected.sources.length > 0 && (
                <section className="block">
                  <h2>
                    <ExternalLink size={18} /> Sources <small>{selected.sources.length}</small>
                  </h2>
                  <div className="sources">
                    {selected.sources.map((source) => (
                      <a href={source.url} target="_blank" rel="noreferrer" key={source.url}>
                        <strong>{source.title}</strong>
                        <p>{source.snippet}</p>
                        <span>
                          {hostname(source.url)}
                          <ExternalLink size={13} />
                        </span>
                      </a>
                    ))}
                  </div>
                </section>
              )}
            </div>
          )}

          {!selected && !loading && (
            <div className="welcome">
              <Search size={28} />
              <h1>Start with a question worth answering.</h1>
              <p>Five specialized agents will plan, research, analyze, verify, and write the result.</p>
            </div>
          )}
        </section>
      </div>
    </main>
  );
}
