import React, { useState, useEffect } from "react";
import { uploadDocument } from "../services/api";
import Flowchart from "./Flowchart";
import MetricsGauge from "./MetricsGauge";
import FactChecker from "./FactChecker";
import SummaryCard from "./SummaryCard";
import RubricCard from "./RubricCard";

const fallbackChartCode = [
  "graph TD",
  "  A[Document Uploaded] --> B[Text Extracted]",
  "  B --> C[Analysis Complete]",
  "  C --> D[Results Displayed]",
].join("\n");

const statusMessages = [
  "Extracting text from document...",
  "Running AI analysis...",
  "Detecting AI generation and plagiarism...",
  "Fact-checking key claims...",
  "Finalizing report...",
];

const PieChart = ({ items = [] }) => {
  if (!Array.isArray(items) || items.length === 0) return null;

  // items: [{label, value}] where value is contribution or weight fraction
  const total = items.reduce((acc, it) => acc + (Number(it.value) || 0), 0);
  if (total <= 0) return null;

  const size = 220;
  const r = 90;
  const cx = size / 2;
  const cy = size / 2;

  const colors = [
    "#0ea5e9",
    "#22c55e",
    "#f59e0b",
    "#a78bfa",
    "#f43f5e",
    "#14b8a6",
  ];

  let angle = -Math.PI / 2;

  const slices = items.map((it, idx) => {
    const fraction = (Number(it.value) || 0) / total;
    const sliceAngle = fraction * Math.PI * 2;
    const startAngle = angle;
    const endAngle = angle + sliceAngle;
    angle = endAngle;

    const x1 = cx + r * Math.cos(startAngle);
    const y1 = cy + r * Math.sin(startAngle);
    const x2 = cx + r * Math.cos(endAngle);
    const y2 = cy + r * Math.sin(endAngle);
    const largeArc = sliceAngle > Math.PI ? 1 : 0;

    const d = [
      `M ${cx} ${cy}`,
      `L ${x1} ${y1}`,
      `A ${r} ${r} 0 ${largeArc} 1 ${x2} ${y2}`,
      "Z",
    ].join(" ");

    return {
      key: `${it.label}-${idx}`,
      d,
      color: colors[idx % colors.length],
      label: it.label,
      percent: fraction * 100,
    };
  });

  return (
    <div style={{ display: "grid", gridTemplateColumns: "240px 1fr", gap: "16px", alignItems: "center" }}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} aria-label="Rubric contribution pie chart">
        {slices.map((s) => (
          <path key={s.key} d={s.d} fill={s.color} />
        ))}
        <circle cx={cx} cy={cy} r={48} fill="#fff" opacity="0.9" />
      </svg>
      <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
        {slices.map((s) => (
          <div key={`leg-${s.key}`} style={{ display: "flex", alignItems: "center", gap: "8px" }}>
            <span style={{ width: 12, height: 12, background: s.color, borderRadius: 3, display: "inline-block" }} />
            <span style={{ fontSize: 13, color: "#0f172a" }}>
              {s.label} — {s.percent.toFixed(1)}%
            </span>
          </div>
        ))}
      </div>
    </div>
  );
};

const FileUpload = () => {
  const [file, setFile] = useState(null);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [loadingMessage, setLoadingMessage] = useState("");
  const [error, setError] = useState(null);

  const cardStyle = {
    background: "rgba(255,255,255,0.92)",
    padding: "22px",
    borderRadius: "14px",
    border: "1px solid rgba(148, 163, 184, 0.35)",
    boxShadow: "0 10px 30px rgba(2, 6, 23, 0.08)",
  };

  const sectionTitleStyle = {
    marginTop: 0,
    borderBottom: "1px solid rgba(148, 163, 184, 0.25)",
    paddingBottom: "10px",
    color: "#0f172a",
    letterSpacing: "0.01em",
  };

  // Messages to cycle through while waiting for the AI
  // Cycle through messages every 5 seconds while loading is true
  useEffect(() => {
    let interval;
    if (loading) {
      let messageIndex = 0;
      setLoadingMessage(statusMessages[0]);
      interval = setInterval(() => {
        messageIndex++;
        if (messageIndex < statusMessages.length) {
          setLoadingMessage(statusMessages[messageIndex]);
        }
      }, 5000); // Change message every 5 seconds
    }
    return () => clearInterval(interval);
  }, [loading]);

  const handleFileChange = (e) => {
    const selectedFile = e.target.files[0];

    // Frontend File Size Validation (5MB Limit)
    if (selectedFile && selectedFile.size > 5 * 1024 * 1024) {
      setError("File is too large. Please select a PDF under 5MB.");
      setFile(null);
      e.target.value = null; // Clear the input
      return;
    }

    setFile(selectedFile);
    setError(null);
  };

  const handleUpload = async () => {
    if (!file) return setError("Please select a valid file first.");

    setLoading(true);
    setError(null);
    setResult(null);

    try {
      const data = await uploadDocument(file);
      setResult(data);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
      setLoadingMessage("");
    }
  };

  return (
    <div style={{ padding: "16px", maxWidth: "920px", margin: "0 auto" }}>
      {/* Polished Upload UI Box */}
      <div
        style={{
          marginBottom: "18px",
          padding: "28px",
          border: "1px dashed rgba(37, 99, 235, 0.55)",
          borderRadius: "16px",
          background: "linear-gradient(135deg, rgba(255,255,255,0.88), rgba(248,250,252,0.88))",
          textAlign: "center",
          boxShadow: "0 10px 30px rgba(2,6,23,0.06)",
          transition: "all 0.3s",
        }}
      >
        <h2 style={{ marginTop: 0, color: "#0f172a", letterSpacing: "0.01em" }}>
          AI Document Evaluator
        </h2>
        <p style={{ color: "#475569", marginBottom: "18px", lineHeight: 1.55 }}>
          Upload a PDF report (Max 5MB) to generate a technical brief, evaluate authenticity,
          and fact-check key methodology claims.
        </p>

        <input
          type="file"
          accept=".pdf"
          onChange={handleFileChange}
          style={{ marginBottom: "14px" }}
        />
        <br />
        <button
          onClick={handleUpload}
          disabled={loading || !file}
          style={{
            padding: "11px 22px",
            fontSize: "15px",
            cursor: loading || !file ? "not-allowed" : "pointer",
            background: loading || !file ? "#cbd5e1" : "linear-gradient(135deg, #2563eb, #0ea5e9)",
            color: "white",
            border: "none",
            borderRadius: "10px",
            fontWeight: 800,
            boxShadow: loading || !file ? "none" : "0 10px 24px rgba(37, 99, 235, 0.20)",
            transition: "transform 0.15s ease, box-shadow 0.15s ease",
          }}
        >
          {loading ? "Evaluating…" : "Upload & Evaluate"}
        </button>

        {/* Dynamic Loading Text */}
        {loading && (
          <div
            style={{
              marginTop: "14px",
              color: "#1d4ed8",
              fontWeight: 800,
              animation: "pulse 1.5s infinite",
              fontSize: 13,
            }}
          >
            {loadingMessage}
          </div>
        )}

        {/* Error Display */}
        {error && (
          <div
            style={{
              marginTop: "14px",
              padding: "10px 12px",
              backgroundColor: "rgba(254, 226, 226, 0.9)",
              color: "#991b1b",
              borderRadius: "10px",
              border: "1px solid rgba(248, 113, 113, 0.35)",
              fontWeight: 700,
            }}
          >
            {error}
          </div>
        )}
      </div>

      {/* Main Results Container */}
      {result && (
        <div
          style={{
            textAlign: "left",
            display: "flex",
            flexDirection: "column",
            gap: "18px",
            animation: "fadeIn 0.5s ease-in",
          }}
        >
          {result.trust_index && (
            <div style={cardStyle}>
              <RubricCard rubricData={result.trust_index} />

              {Array.isArray(result.trust_index.breakdown) && result.trust_index.breakdown.length > 0 && (
                <div style={{ marginTop: 14 }}>
                  <h4 style={{ margin: "0 0 8px 0", color: "#0f172a" }}>
                    Rubric Breakdown
                  </h4>
                  <PieChart
                    items={result.trust_index.breakdown
                      .filter((b) => Number(b.contribution) > 0)
                      .map((b) => ({ label: b.label, value: Number(b.contribution) }))}
                  />
                </div>
              )}
            </div>
          )}

          {result.authenticity && (
            <div style={cardStyle}>
              <h3 style={sectionTitleStyle}>Authenticity</h3>

              {typeof result.authenticity.ai_probability_percent === "number" && (
                <MetricsGauge
                  label="AI Generation Probability"
                  percentage={result.authenticity.ai_probability_percent}
                  isDanger={true}
                />
              )}
              {typeof result.authenticity.plagiarism_percent === "number" && (
                <MetricsGauge
                  label="Plagiarism Detected"
                  percentage={result.authenticity.plagiarism_percent}
                  isDanger={true}
                />
              )}

              {Array.isArray(result.authenticity.ai_examples) && result.authenticity.ai_examples.length > 0 && (
                <div style={{ marginTop: 14 }}>
                  <h4 style={{ margin: "0 0 8px 0", color: "#0f172a" }}>
                    Most AI-like snippets (examples)
                  </h4>
                  <ol style={{ margin: 0, paddingLeft: 18, color: "#334155", lineHeight: 1.65 }}>
                    {result.authenticity.ai_examples.slice(0, 10).map((ex, idx) => (
                      <li key={`ai-ex-${idx}`} style={{ marginBottom: 8 }}>
                        <span>{ex.sentence}</span>
                        {typeof ex.ai_score === "number" && (
                          <span style={{ marginLeft: 8, fontSize: 12, color: "#64748b" }}>
                            ({ex.ai_score}%)
                          </span>
                        )}
                      </li>
                    ))}
                  </ol>
                </div>
              )}
            </div>
          )}

          {Array.isArray(result.verification) && result.verification.length > 0 && (
            <div style={cardStyle}>
              <FactChecker claims={result.verification} />
            </div>
          )}

          {result.evaluation && (
            <div style={cardStyle}>
              <SummaryCard evaluation={result.evaluation} />
            </div>
          )}
        </div>
      )}

      <style>{`
        @keyframes pulse { 0% { opacity: 1; } 50% { opacity: 0.55; } 100% { opacity: 1; } }
        @keyframes fadeIn { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: translateY(0); } }
        button:hover { transform: translateY(-1px); }
      `}</style>
    </div>
  );
};

export default FileUpload;
