import React from "react";

const FactChecker = ({ claims }) => {
  if (!claims || claims.length === 0) return null;

  const getStatusStyle = (status) => {
    switch (status) {
      case "Verified":
        return { bg: "rgba(236, 253, 243, 0.75)", text: "#166534", border: "rgba(34, 197, 94, 0.28)" };
      case "Contradicted":
        return { bg: "rgba(254, 242, 242, 0.75)", text: "#991b1b", border: "rgba(239, 68, 68, 0.24)" };
      default:
        return { bg: "rgba(255, 247, 237, 0.75)", text: "#b45309", border: "rgba(245, 158, 11, 0.25)" };
    }
  };

  return (
    <div>
      <div style={{ borderBottom: "1px solid rgba(148, 163, 184, 0.25)", paddingBottom: "10px", marginBottom: "15px" }}>
        <h3 style={{ margin: 0, color: "#0f172a" }}>Fact Verification (technical claims)</h3>
        <p style={{ margin: "6px 0 0 0", fontSize: "12.5px", color: "#64748b", lineHeight: 1.45 }}>
          Focuses on methodology, models, metrics, and system design (ignores names/dates).
        </p>
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
        {claims.map((item, index) => {
          const styles = getStatusStyle(item.status);

          return (
            <div
              key={index}
              style={{
                padding: "14px",
                borderRadius: "12px",
                backgroundColor: styles.bg,
                border: `1px solid ${styles.border}`,
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12 }}>
                <strong style={{ fontSize: "14.5px", flex: 1, color: "#0f172a", lineHeight: 1.45 }}>
                  “{item.claim}”
                </strong>
                <span
                  style={{
                    padding: "5px 10px",
                    borderRadius: "999px",
                    fontSize: "12px",
                    fontWeight: 900,
                    backgroundColor: styles.text,
                    color: "white",
                    whiteSpace: "nowrap",
                    boxShadow: "0 10px 18px rgba(2, 6, 23, 0.08)",
                  }}
                >
                  {item.status}
                </span>
              </div>

              {item.source_context && (
                <div style={{ marginTop: 10, fontSize: 13, color: "#475569", lineHeight: 1.5 }}>
                  <div style={{ fontWeight: 800, color: "#0f172a", marginBottom: 4 }}>Evidence</div>
                  <div style={{ whiteSpace: "pre-wrap" }}>{item.source_context}</div>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};

export default FactChecker;