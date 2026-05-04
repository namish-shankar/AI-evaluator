import React from "react";

const RubricCard = ({ rubricData }) => {
  if (!rubricData) return null;

  const criteriaList = Array.isArray(rubricData.criteria) ? rubricData.criteria : [];
  const breakdown = Array.isArray(rubricData.breakdown) ? rubricData.breakdown : [];

  return (
    <div
      style={{
        background: "#ffffff",
        padding: "20px",
        borderRadius: "8px",
        border: "1px solid #dee2e6",
        boxShadow: "0 2px 4px rgba(0,0,0,0.05)",
      }}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "flex-start",
          gap: "14px",
          borderBottom: "1px solid #eee",
          paddingBottom: "12px",
          marginBottom: "12px",
        }}
      >
        <div>
          <h2 style={{ margin: 0, fontSize: 20, color: "#0f172a" }}>
            Trust Index (Rubric)
          </h2>
          <p style={{ margin: "6px 0 0 0", fontSize: 13, color: "#64748b" }}>
            Weighted average across available criteria (missing criteria are excluded and weights are re-normalized).
          </p>
        </div>

        <div style={{ textAlign: "right" }}>
          <div style={{ fontSize: 34, fontWeight: 900, color: "#2563eb", lineHeight: 1 }}>
            {Number(rubricData.score || 0).toFixed(1)}
            <span style={{ fontSize: 16, fontWeight: 700, color: "#64748b" }}>
              /10
            </span>
          </div>
          {rubricData.grading_scale && (
            <div style={{ marginTop: 4, fontSize: 13, fontWeight: 700, color: "#334155" }}>
              {rubricData.grading_scale}
            </div>
          )}
        </div>
      </div>

      {criteriaList.length > 0 && (
        <div style={{ marginBottom: 12 }}>
          <div style={{ fontSize: 13, fontWeight: 800, color: "#0f172a", marginBottom: 8 }}>
            Criteria Used ({criteriaList.length})
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            {criteriaList.map((crit, idx) => (
              <span
                key={`${crit}-${idx}`}
                style={{
                  padding: "6px 10px",
                  background: "#eff6ff",
                  color: "#1d4ed8",
                  fontSize: 12,
                  fontWeight: 800,
                  borderRadius: 999,
                  border: "1px solid #bfdbfe",
                }}
              >
                {crit}
              </span>
            ))}
          </div>
        </div>
      )}

      {breakdown.length > 0 && (
        <div style={{ marginTop: 10 }}>
          <div style={{ fontSize: 13, fontWeight: 800, color: "#0f172a", marginBottom: 8 }}>
            Weights (normalized)
          </div>
          <ul style={{ margin: 0, paddingLeft: 18, color: "#334155", lineHeight: 1.6 }}>
            {breakdown.map((b, idx) => (
              <li key={`w-${b.key || idx}`}>
                <strong>{b.label}:</strong> {(Number(b.normalized_weight) * 100).toFixed(1)}%
              </li>
            ))}
          </ul>
        </div>
      )}

      {rubricData.formula && (
        <div style={{ marginTop: 12, background: "#f8fafc", border: "1px solid #e2e8f0", borderRadius: 8, padding: 10 }}>
          <div style={{ fontSize: 13, fontWeight: 800, color: "#0f172a", marginBottom: 6 }}>
            Scoring Formula
          </div>
          <code style={{ fontSize: 12, color: "#334155" }}>{rubricData.formula}</code>
        </div>
      )}
    </div>
  );
};

export default RubricCard;