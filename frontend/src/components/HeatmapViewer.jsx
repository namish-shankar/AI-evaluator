import React, { useState } from 'react';

export default function HeatmapViewer({ chunks }) {
  const [hoveredScore, setHoveredScore] = useState(null);

  // Helper to determine background color based on AI probability
  const getHighlightColor = (score) => {
    if (score > 80) return 'bg-red-200 text-red-900'; // High AI
    if (score > 50) return 'bg-yellow-100 text-yellow-900'; // Mixed
    return 'bg-green-100 text-green-900'; // Human
  };

  return (
    <div className="bg-white p-6 rounded-xl shadow-md border border-gray-100 mt-6">
      <div className="flex justify-between items-center mb-4">
        <h3 className="text-xl font-bold text-gray-800">AI Authorship Heatmap</h3>
        <div className="flex space-x-2 text-xs">
          <span className="px-2 py-1 bg-red-200 rounded text-red-800">Likely AI</span>
          <span className="px-2 py-1 bg-yellow-100 rounded text-yellow-800">Mixed</span>
          <span className="px-2 py-1 bg-green-100 rounded text-green-800">Human</span>
        </div>
      </div>
      
      {hoveredScore !== null && (
        <div className="mb-4 p-2 bg-gray-800 text-white text-sm rounded transition-all">
          Estimated AI Probability for highlighted section: <strong>{hoveredScore}%</strong>
        </div>
      )}

      <div className="leading-relaxed space-y-3 font-serif text-gray-700 max-h-96 overflow-y-auto p-4 border rounded">
        {chunks.map((chunk, index) => (
          <span 
            key={index} 
            className={`transition-colors duration-200 cursor-pointer p-1 rounded ${getHighlightColor(chunk.ai_score)}`}
            onMouseEnter={() => setHoveredScore(chunk.ai_score)}
            onMouseLeave={() => setHoveredScore(null)}
          >
            {chunk.text}{" "}
          </span>
        ))}
      </div>
    </div>
  );
}