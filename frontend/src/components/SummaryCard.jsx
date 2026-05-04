import React from "react";

const AssessmentChart = ({ visualMetrics = [] }) => {
  if (!Array.isArray(visualMetrics) || visualMetrics.length === 0) {
    return null;
  }

  // Filter out invalid/zero metrics so charts vary report-to-report
  const filtered = visualMetrics.filter(
    (m) => m && (Number(m.value) || 0) > 0 && String(m.label || "").trim()
  );
  if (filtered.length === 0) return null;

  const width = 700;
  const barHeight = 24;
  const gap = 16;
  const leftPad = 180;
  const rightPad = 30;
  const topPad = 12;
  const usableWidth = width - leftPad - rightPad;
  const height = topPad * 2 + filtered.length * (barHeight + gap);

  return (
    <svg
      width="100%"
      viewBox={`0 0 ${width} ${height}`}
      role="img"
      aria-label="Report quality metrics chart"
    >
      {filtered.map((metric, index) => {
        const y = topPad + index * (barHeight + gap);
        const safeValue = Math.max(0, Math.min(100, Number(metric.value) || 0));
        const barWidth = (safeValue / 100) * usableWidth;

        return (
          <g key={`${metric.label}-${index}`}>
            <text x={10} y={y + 17} fill="#334155" fontSize="13">
              {metric.label}
            </text>
            <rect
              x={leftPad}
              y={y}
              width={usableWidth}
              height={barHeight}
              rx={6}
              fill="#e2e8f0"
            />
            <rect
              x={leftPad}
              y={y}
              width={barWidth}
              height={barHeight}
              rx={6}
              fill="#0ea5e9"
            />
            <text
              x={leftPad + usableWidth + 8}
              y={y + 17}
              fill="#0f172a"
              fontSize="12"
            >
              {safeValue.toFixed(1)}%
            </text>
          </g>
        );
      })}
    </svg>
  );
};

const SummaryCard = ({ evaluation }) => {
  if (!evaluation) {
    return null;
  }

  const sectionHeader = {
    marginTop: 16,
    borderBottom: "1px solid rgba(148, 163, 184, 0.25)",
    paddingBottom: "10px",
    color: "#0f172a",
    letterSpacing: "0.01em",
  };

  const findings = Array.isArray(evaluation.key_findings)
    ? evaluation.key_findings.filter((f) => String(f || "").trim())
    : [];
  const tableColumns = Array.isArray(evaluation.table_data?.columns)
    ? evaluation.table_data.columns
    : [];
  const tableRows = Array.isArray(evaluation.table_data?.rows)
    ? evaluation.table_data.rows
    : [];
  const assessment = evaluation.report_assessment || {};
  const strengths = Array.isArray(assessment.strengths)
    ? assessment.strengths.filter((s) => String(s || "").trim())
    : [];
  const weaknesses = Array.isArray(assessment.weaknesses)
    ? assessment.weaknesses.filter((s) => String(s || "").trim())
    : [];
  const visualMetrics = Array.isArray(assessment.visual_metrics)
    ? assessment.visual_metrics
    : [];
  const plotImage = assessment.plot_image_base64 || "";
  const numericPlot = assessment.numeric_plot_base64 || "";
  const numericSignals = assessment.numeric_signals || {};

  return (
    <div>
      {findings.length > 0 && (
        <>
          <h3 style={{ ...sectionHeader, marginTop: 0 }}>Key Findings</h3>
          <ul style={{ lineHeight: "1.75", paddingLeft: "20px", margin: "0 0 10px 0", color: "#0f172a" }}>
            {findings.map((finding, index) => (
              <li key={`${finding}-${index}`} style={{ marginBottom: "8px", color: "#334155" }}>
                {finding}
              </li>
            ))}
          </ul>
        </>
      )}

      {numericPlot && (
        <div style={{ marginTop: 14 }}>
          <h3 style={{ ...sectionHeader, marginTop: 0 }}>Numeric Signals (non-zero)</h3>
          <img
            src={numericPlot}
            alt="Numeric signals bar chart"
            style={{
              width: "100%",
              maxWidth: "820px",
              border: "1px solid rgba(148, 163, 184, 0.35)",
              borderRadius: "12px",
              background: "#fff",
            }}
          />
          {numericSignals && Object.keys(numericSignals).length > 0 && (
            <p style={{ margin: "10px 0 0 0", fontSize: 12, color: "#64748b" }}>
              Plotted: {Object.keys(numericSignals).slice(0, 12).join(", ")}
            </p>
          )}
        </div>
      )}

      {Array.isArray(visualMetrics) && visualMetrics.length > 0 && (
        <>
          <h3 style={sectionHeader}>Report Metrics (extracted)</h3>
          <AssessmentChart visualMetrics={visualMetrics} />

          {plotImage && (
            <div style={{ marginTop: 14 }}>
              <h4 style={{ margin: "0 0 8px 0", color: "#0f172a" }}>Generated Plot</h4>
              <img
                src={plotImage}
                alt="Report metrics plot"
                style={{
                  width: "100%",
                  maxWidth: "820px",
                  border: "1px solid rgba(148, 163, 184, 0.35)",
                  borderRadius: "12px",
                  background: "#fff",
                }}
              />
            </div>
          )}
        </>
      )}

      {(strengths.length > 0 || weaknesses.length > 0) && (
        <>
          <h3 style={sectionHeader}>Strengths and Weaknesses</h3>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "14px" }}>
            {strengths.length > 0 && (
              <div
                style={{
                  background: "rgba(236, 253, 243, 0.85)",
                  border: "1px solid rgba(34, 197, 94, 0.25)",
                  borderRadius: "12px",
                  padding: "12px",
                }}
              >
                <h4 style={{ margin: "0 0 8px 0", color: "#166534" }}>Strengths</h4>
                <ul style={{ margin: 0, paddingLeft: "20px", lineHeight: "1.65", color: "#0f172a" }}>
                  {strengths.map((item, idx) => (
                    <li key={`strength-${idx}`} style={{ color: "#14532d" }}>{item}</li>
                  ))}
                </ul>
              </div>
            )}

            {weaknesses.length > 0 && (
              <div
                style={{
                  background: "rgba(254, 242, 242, 0.85)",
                  border: "1px solid rgba(239, 68, 68, 0.22)",
                  borderRadius: "12px",
                  padding: "12px",
                }}
              >
                <h4 style={{ margin: "0 0 8px 0", color: "#991b1b" }}>Weaknesses</h4>
                <ul style={{ margin: 0, paddingLeft: "20px", lineHeight: "1.65" }}>
                  {weaknesses.map((item, idx) => (
                    <li key={`weakness-${idx}`} style={{ color: "#7f1d1d" }}>{item}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </>
      )}

      {tableColumns.length > 0 && tableRows.length > 0 && (
        <>
          <h3 style={sectionHeader}>Extracted Table</h3>
          <div style={{ overflowX: "auto", border: "1px solid rgba(148, 163, 184, 0.30)", borderRadius: 12 }}>
            <table style={{ width: "100%", borderCollapse: "separate", borderSpacing: 0, background: "rgba(255,255,255,0.9)" }}>
              <thead>
                <tr>
                  {tableColumns.map((column, idx) => (
                    <th
                      key={`${column}-${idx}`}
                      style={{
                        textAlign: "left",
                        borderBottom: "1px solid rgba(148, 163, 184, 0.30)",
                        padding: "10px 12px",
                        background: "rgba(241, 245, 249, 0.9)",
                        color: "#0f172a",
                        fontSize: 13,
                        fontWeight: 800,
                      }}
                    >
                      {column}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {tableRows.map((row, rowIndex) => (
                  <tr key={`row-${rowIndex}`}>
                    {row.map((cell, cellIndex) => (
                      <td
                        key={`cell-${rowIndex}-${cellIndex}`}
                        style={{
                          padding: "10px 12px",
                          borderBottom: "1px solid rgba(226, 232, 240, 0.9)",
                          color: "#334155",
                          fontSize: "14px",
                          verticalAlign: "top",
                        }}
                      >
                        {String(cell ?? "").trim()}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
};

export default SummaryCard;
